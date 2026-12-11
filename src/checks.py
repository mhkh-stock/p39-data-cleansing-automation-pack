"""P39 — verification suite: independently recompute the whole
pipeline from the raw drops and compare it with the database, the
workbook (recalculated in LibreOffice), the report PDF and the
summary JSON. Every check is a claim the pack makes; a failing
check keeps the pack open.

Groups: schema · per-run manifest counts (defects planted vs
re-found, exactly) · revenue bridge per run · cleaned files ·
DQ scores · run-log completeness · idempotency · dictionary
coverage · SQL audit tables · workbook recalc · report + JSON.

Usage:  python3 src/checks.py     (after the full build; expect
        0 failures)
"""
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "margalla.db"
OUT = ROOT / "outputs"
RUNS = ["week1", "week2", "week3"]
DEFECT_CLASSES = ["exact_duplicate", "fuzzy_duplicate", "product_variant",
                  "category_variant", "city_variant", "date_format",
                  "amount_as_text", "qty_as_text", "phone_format",
                  "email_invalid", "whitespace", "missing_qty_price",
                  "negative_qty_return"]

CHECKS = []
FAILS = []


def check(name, ok, detail=""):
    CHECKS.append(name)
    if not ok:
        FAILS.append((name, detail))
        print(f"FAIL: {name} — {detail}")


def close(a, b, tol=0.01):
    return abs(a - b) <= tol


def parse_amount(v):
    if v == "" or v is None:
        return None
    return float(str(v).replace("Rs.", "").replace(",", "").strip())


def parse_qty(v):
    if v == "" or v is None:
        return None
    m = re.match(r"^(-?\d+)", str(v).strip())
    return int(m.group(1)) if m else None


def main():
    with open(ROOT / "data" / "raw" / "data_manifest.json") as f:
        manifest = json.load(f)
    with open(OUT / "run_history.json") as f:
        history = json.load(f)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # ---------- 1. schema ----------
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("staging_messy", "messy_sales", "std_dictionary",
              "clean_sales", "quarantine", "cleaning_decisions",
              "dq_scores", "run_history", "run_attempts",
              "duplicate_candidates_exact", "duplicate_candidates_fuzzy",
              "standardisation_audit", "completeness", "run_summary"):
        check(f"schema: table {t} exists", t in tables)
    for run_id in RUNS:
        check(f"schema: messy_sales has rows for {run_id}",
              conn.execute("SELECT COUNT(*) FROM messy_sales WHERE "
                           "run_id = ?", (run_id,)).fetchone()[0] > 0)

    # ---------- 2. per-run manifest counts (planted vs re-found) ----
    for run_id in RUNS:
        m = manifest["weeks"][run_id]
        mc, tc = m["counts"], m["totals"]
        rh = next(r for r in history["runs"] if r["run_id"] == run_id)
        check(f"{run_id}: rows in == manifest ({mc['rows_in_file']})",
              rh["rows_in"] == mc["rows_in_file"],
              f"run_history {rh['rows_in']} vs manifest "
              f"{mc['rows_in_file']}")
        check(f"{run_id}: rows clean == manifest ({mc['rows_clean']})",
              rh["rows_clean"] == mc["rows_clean"])
        check(f"{run_id}: quarantined == manifest "
              f"({mc['rows_quarantined']})",
              rh["rows_quarantined"] == mc["rows_quarantined"])
        check(f"{run_id}: duplicates removed == manifest "
              f"({mc['duplicates_removed']})",
              rh["duplicates_removed"] == mc["duplicates_removed"])
        check(f"{run_id}: total defects == planted "
              f"({mc['total_defects']})",
              rh["total_defects"] == mc["total_defects"],
              f"run_history {rh['total_defects']} vs planted "
              f"{mc['total_defects']}")
        # defect counts per class, re-found exactly as planted
        db_counts = Counter(
            r["defect_type"] for r in conn.execute(
                "SELECT defect_type FROM cleaning_decisions WHERE "
                "run_id = ?", (run_id,)))
        for cls in DEFECT_CLASSES:
            planted = mc[cls]
            found = db_counts.get(cls, 0)
            check(f"{run_id}: {cls} re-found exactly ({planted})",
                  found == planted, f"found {found}, planted {planted}")
        # revenue bridge per run
        check(f"{run_id}: revenue before == manifest",
              close(rh["revenue_before_pkr"], tc["revenue_before_pkr"]),
              f"{rh['revenue_before_pkr']} vs "
              f"{tc['revenue_before_pkr']}")
        check(f"{run_id}: revenue after == manifest",
              close(rh["revenue_after_pkr"], tc["revenue_after_pkr"]))
        check(f"{run_id}: duplicate revenue == manifest",
              close(rh["duplicate_revenue_pkr"],
                    tc["duplicate_revenue_pkr"]))
        check(f"{run_id}: bridge closes (before - dups == after)",
              close(rh["revenue_before_pkr"]
                    - rh["duplicate_revenue_pkr"],
                    rh["revenue_after_pkr"]))
        # independent recompute of revenue from the raw drop file
        with open(ROOT / "data" / "raw" / "drops" /
                  f"sales_{run_id}_SAMPLE.csv", newline="") as f:
            raw_rows = list(csv.DictReader(f))
        rev_raw = round(sum(a for a in (parse_amount(r["line_amount_pkr"])
                                        for r in raw_rows)
                            if a is not None), 2)
        check(f"{run_id}: revenue before recomputed from the raw CSV",
              close(rev_raw, rh["revenue_before_pkr"]),
              f"recomputed {rev_raw} vs {rh['revenue_before_pkr']}")
        check(f"{run_id}: DQ after >= 99.9%",
              rh["dq_after_pct"] >= 99.9, f"{rh['dq_after_pct']}%")
        check(f"{run_id}: DQ improved (after > before)",
              rh["dq_after_pct"] > rh["dq_before_pct"])
        check(f"{run_id}: rules_version is 1.0",
              rh["rules_version"] == "1.0", rh["rules_version"])
        check(f"{run_id}: status is completed",
              rh["status"] == "completed")

    # ---------- 3. cleaned files ----------
    for run_id in RUNS:
        rh = next(r for r in history["runs"] if r["run_id"] == run_id)
        path = OUT / f"cleaned_{run_id}_SAMPLE.csv"
        check(f"{run_id}: cleaned CSV exists", path.exists())
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        check(f"{run_id}: cleaned CSV row count == rows_clean",
              len(rows) == rh["rows_clean"],
              f"{len(rows)} vs {rh['rows_clean']}")
        check(f"{run_id}: cleaned CSV hash == run_history hash",
              hashlib.sha256(path.read_bytes()).hexdigest()
              == rh["cleaned_file_sha256"])
        check(f"{run_id}: all dates ISO YYYY-MM-DD",
              all(re.match(r"^\d{4}-\d{2}-\d{2}$", r["sale_date"])
                  for r in rows))
        check(f"{run_id}: every amount == qty x unit price",
              all(close(float(r["line_amount_pkr"]),
                        int(r["qty"]) * float(r["unit_price_pkr"]))
                  for r in rows))
        check(f"{run_id}: no duplicate sale_id in the clean file",
              len({r["sale_id"] for r in rows}) == len(rows))
        check(f"{run_id}: no duplicate (order, product, qty, price, "
              "amount, customer) in the clean file",
              len({(r["order_id"], r["product"], r["qty"],
                    r["unit_price_pkr"], r["line_amount_pkr"],
                    r["customer_id"]) for r in rows}) == len(rows))
        check(f"{run_id}: clean CSV revenue == revenue after",
              close(sum(float(r["line_amount_pkr"]) for r in rows),
                    rh["revenue_after_pkr"]))
        check(f"{run_id}: clean CSV rows == clean_sales table",
              len(rows) == conn.execute(
                  "SELECT COUNT(*) FROM clean_sales WHERE run_id = ?",
                  (run_id,)).fetchone()[0])
        check(f"{run_id}: no 'Rs.' or comma amounts left",
              all("Rs." not in r["line_amount_pkr"]
                  and "," not in r["line_amount_pkr"] for r in rows))
        check(f"{run_id}: no 'pcs' quantities left",
              all("pcs" not in r["qty"] for r in rows))
        check(f"{run_id}: phones all 03XX-XXXXXXX",
              all(re.match(r"^03\d\d-\d{7}$", r["phone"]) for r in rows))

    # ---------- 4. DQ scores ----------
    for run_id in RUNS:
        rh = next(r for r in history["runs"] if r["run_id"] == run_id)
        for dim in ("completeness", "validity", "consistency",
                    "uniqueness", "overall"):
            row = conn.execute(
                "SELECT before_pct, after_pct FROM dq_scores WHERE "
                "run_id = ? AND dimension = ?", (run_id, dim)).fetchone()
            check(f"{run_id}: dq_scores has {dim}", row is not None)
        overall = conn.execute(
            "SELECT before_pct, after_pct FROM dq_scores WHERE run_id = ?"
            " AND dimension = 'overall'", (run_id,)).fetchone()
        check(f"{run_id}: overall DQ before == run_history",
              close(overall["before_pct"], rh["dq_before_pct"]))
        check(f"{run_id}: overall DQ after == run_history",
              close(overall["after_pct"], rh["dq_after_pct"]))
        mean_after = conn.execute(
            "SELECT ROUND(AVG(after_pct), 2) FROM dq_scores WHERE "
            "run_id = ? AND dimension != 'overall'",
            (run_id,)).fetchone()[0]
        check(f"{run_id}: overall after == mean of the four dimensions",
              close(mean_after, rh["dq_after_pct"]),
              f"mean {mean_after} vs {rh['dq_after_pct']}")

    # ---------- 5. run-log completeness ----------
    check("run log: exactly 3 completed runs",
          len(history["runs"]) == 3, str(len(history["runs"])))
    check("run log: week1, week2, week3 all present, no gaps",
          [r["run_id"] for r in history["runs"]] == RUNS)
    check("run log: run_history table == 3 rows",
          conn.execute("SELECT COUNT(*) FROM run_history").fetchone()[0]
          == 3)
    for run_id in RUNS:
        drop = ROOT / "data" / "raw" / "drops" / f"sales_{run_id}_SAMPLE.csv"
        rh = next(r for r in history["runs"] if r["run_id"] == run_id)
        check(f"run log: {run_id} file hash matches the drop file",
              hashlib.sha256(drop.read_bytes()).hexdigest()
              == rh["file_sha256"])
        check(f"run log: {run_id} finished after it started",
              rh["finished_at"] >= rh["started_at"])
    n_cleaned = conn.execute(
        "SELECT COUNT(*) FROM run_attempts WHERE outcome = 'cleaned'"
    ).fetchone()[0]
    n_skipped = conn.execute(
        "SELECT COUNT(*) FROM run_attempts "
        "WHERE outcome = 'skipped_duplicate'").fetchone()[0]
    check("run log: 3 cleaned attempts logged", n_cleaned == 3,
          str(n_cleaned))
    check("run log: >= 3 skipped_duplicate attempts logged "
          "(idempotency demo)", n_skipped >= 3, str(n_skipped))
    check("run log: attempts == run_history.json attempts",
          n_cleaned + n_skipped == len(history["attempts"]))

    # ---------- 6. idempotency ----------
    check("idempotency: still 3 completed runs after the re-run",
          conn.execute("SELECT COUNT(*) FROM run_history").fetchone()[0]
          == 3)
    total_clean = conn.execute(
        "SELECT COUNT(*) FROM clean_sales").fetchone()[0]
    check("idempotency: clean_sales total == 1848 (no double-count)",
          total_clean == sum(r["rows_clean"] for r in history["runs"]),
          str(total_clean))
    total_rev = conn.execute(
        "SELECT ROUND(SUM(line_amount_pkr), 2) FROM clean_sales"
    ).fetchone()[0]
    check("idempotency: total clean revenue unchanged",
          close(total_rev, history["totals"]["revenue_after_pkr"]),
          str(total_rev))
    for run_id in RUNS:
        rh = next(r for r in history["runs"] if r["run_id"] == run_id)
        path = OUT / f"cleaned_{run_id}_SAMPLE.csv"
        check(f"idempotency: {run_id} cleaned hash still matches",
              hashlib.sha256(path.read_bytes()).hexdigest()
              == rh["cleaned_file_sha256"])

    # ---------- 7. dictionary coverage ----------
    n_dict = conn.execute(
        "SELECT COUNT(*) FROM std_dictionary").fetchone()[0]
    check("dictionary: 153 rows", n_dict == 153, str(n_dict))
    check("dictionary: matches the manifest count",
          n_dict == manifest["totals"]["dictionary_rows"])
    dict_rows = conn.execute(
        "SELECT field, raw_variant, canonical_value FROM std_dictionary"
    ).fetchall()
    canon = {f: {r[2] for r in dict_rows if r[0] == f}
             for f in ("product", "category", "city")}
    check("dictionary: every variant maps to a known canonical value",
          all(r[2] in canon[r[0]] for r in dict_rows))
    for field, cls in (("product", "product_variant"),
                       ("category", "category_variant"),
                       ("city", "city_variant")):
        planted = set()
        for run_id in RUNS:
            for d in manifest["weeks"][run_id]["planted_defects"][cls]:
                planted.add(d["raw_value"])
        missing = [v for v in planted
                   if (field, v) not in
                   {(r[0], r[1]) for r in dict_rows}]
        check(f"dictionary: every planted {cls} variant is mapped "
              f"({len(planted)} variants)", not missing, str(missing[:3]))
    # every canonical value in the clean files is a known canonical
    for field in ("product", "category", "city"):
        bad = conn.execute(
            f"SELECT COUNT(*) FROM clean_sales WHERE {field} NOT IN "
            f"(SELECT canonical_value FROM std_dictionary WHERE "
            f"field = ?)", (field,)).fetchone()[0]
        check(f"dictionary: clean {field} values are all canonical",
              bad == 0, str(bad))

    # ---------- 8. SQL audit tables ----------
    for run_id in RUNS:
        m = manifest["weeks"][run_id]["counts"]
        exact_groups = conn.execute(
            "SELECT COUNT(*) FROM duplicate_candidates_exact WHERE "
            "run_id = ?", (run_id,)).fetchone()[0]
        check(f"audit: {run_id} exact-duplicate groups == planted exact "
              f"({m['exact_duplicate']})",
              exact_groups == m["exact_duplicate"], str(exact_groups))
        fuzzy_groups = conn.execute(
            "SELECT COUNT(*) FROM duplicate_candidates_fuzzy WHERE "
            "run_id = ?", (run_id,)).fetchone()[0]
        check(f"audit: {run_id} fuzzy-duplicate groups == exact + fuzzy "
              f"({m['exact_duplicate'] + m['fuzzy_duplicate']})",
              fuzzy_groups == m["exact_duplicate"] + m["fuzzy_duplicate"],
              str(fuzzy_groups))
        blanks_qty = conn.execute(
            "SELECT blanks FROM completeness WHERE run_id = ? AND "
            "column_name = 'qty'", (run_id,)).fetchone()[0]
        check(f"audit: {run_id} blank qty == planted missing "
              f"({m['missing_qty_price']})",
              blanks_qty == m["missing_qty_price"], str(blanks_qty))
    check("audit: run_summary TOTAL row matches run_history totals",
          close(conn.execute(
              "SELECT revenue_after_pkr FROM run_summary WHERE "
              "run_id = 'TOTAL'").fetchone()[0],
              history["totals"]["revenue_after_pkr"]))
    check("audit: run_summary has 3 run rows + TOTAL",
          conn.execute("SELECT COUNT(*) FROM run_summary").fetchone()[0]
          == 4)

    # ---------- 9. workbook recalc ----------
    recalc = OUT / ".recalc" / "run_log_workbook_SAMPLE.xlsx"
    check("workbook: recalc copy exists (LibreOffice ran)", recalc.exists())
    if recalc.exists():
        wb = load_workbook(recalc, data_only=True)
        check("workbook: all 7 sheets present",
              wb.sheetnames == ["Run History", "Summary", "Defects by Run",
                                "Defect Register", "Quarantine",
                                "Dictionary", "Data Dictionary"],
              str(wb.sheetnames))
        errors = [(ws.title, c.coordinate, c.value)
                  for ws in wb.worksheets for row in ws.iter_rows()
                  for c in row
                  if isinstance(c.value, str) and c.value.startswith("#")]
        check("workbook: zero error values after recalc", not errors,
              str(errors[:3]))
        sm = wb["Summary"]
        expected = {
            2: 3, 3: 1902, 4: 1848, 5: 42, 6: 12, 7: 396,
            8: 19645756.0, 9: 19196237.0, 10: 449519.0,
        }
        for row, val in expected.items():
            got = sm.cell(row=row, column=2).value
            check(f"workbook: Summary row {row} == {val}",
                  got is not None and close(float(got), float(val)),
                  f"got {got}")
        for row in (11, 12, 13, 14, 15, 16):
            got = sm.cell(row=row, column=2).value
            check(f"workbook: Summary row {row} calculated (not blank)",
                  got is not None, f"got {got}")
        check("workbook: best DQ after (MAXIFS) == 99.98%",
              close(sm.cell(row=14, column=2).value, 0.9998, tol=0.0001),
              str(sm.cell(row=14, column=2).value))
        check("workbook: median DQ after (AGGREGATE) == 99.98%",
              close(sm.cell(row=16, column=2).value, 0.9998, tol=0.0001),
              str(sm.cell(row=16, column=2).value))
        check("workbook: re-runs skipped == 3",
              sm.cell(row=17, column=2).value == 3,
              str(sm.cell(row=17, column=2).value))
        rh = wb["Run History"]
        check("workbook: Run History TOTAL rows in == 1902",
              rh.cell(row=6, column=3).value == 1902)
        check("workbook: Run History TOTAL revenue after == 19196237",
              close(rh.cell(row=6, column=9).value, 19196237.0))
        db = wb["Defects by Run"]
        total_row = 3 + len(DEFECT_CLASSES)
        check("workbook: Defects by Run TOTAL == 396",
              db.cell(row=total_row, column=5).value == 396,
              str(db.cell(row=total_row, column=5).value))
        dr = wb["Defect Register"]
        check("workbook: Defect Register has 396 rows",
              dr.max_row == 2 + 396, str(dr.max_row))
        qn = wb["Quarantine"]
        check("workbook: Quarantine has 12 rows",
              qn.max_row == 2 + 12, str(qn.max_row))
        dc = wb["Dictionary"]
        check("workbook: Dictionary has 153 rows",
              dc.max_row == 2 + 153, str(dc.max_row))

    # ---------- 10. report + JSON ----------
    pdf = OUT / "before_after_report_SAMPLE.pdf"
    check("report: PDF exists", pdf.exists())
    if pdf.exists():
        data = pdf.read_bytes()
        pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
        check("report: PDF has 4 pages", pages == 4, f"{pages} pages")
        check("report: PDF is not empty (>50 KB)", len(data) > 50000,
              f"{len(data)} bytes")
    for chart in ("defects_by_type.png", "dq_trend.png",
                  "revenue_before_after.png"):
        p = OUT / chart
        check(f"charts: {chart} exists and is not empty",
              p.exists() and p.stat().st_size > 10000,
              f"{p.stat().st_size if p.exists() else 0} bytes")
    check("json: run_history.json totals match the DB",
          close(history["totals"]["revenue_after_pkr"], total_rev))
    check("json: 396 defects across all runs",
          history["totals"]["total_defects"] == 396)
    check("json: 3 runs, 6 attempts logged",
          history["totals"]["runs_completed"] == 3
          and history["totals"]["attempts_logged"] == 6,
          f"{history['totals']}")

    conn.close()
    # ---- 11. variant-input regression (deep review) ----
    with tempfile.TemporaryDirectory() as td:
        var = Path(td) / "p39"
        shutil.copytree(ROOT, var, ignore=shutil.ignore_patterns(
            "*.db", ".recalc", "__pycache__"))
        # a distinct week4 (new sale_ids/dates) + two bad rows in week1
        w3 = list(csv.DictReader(open(
            var / "data/raw/drops/sales_week3_SAMPLE.csv")))
        w4 = [dict(r, sale_id=r["sale_id"].replace("WEEK3", "WEEK4"),
                   order_id=r["order_id"].replace("WEEK3", "WEEK4"))
              for r in w3]
        with open(var / "data/raw/drops/sales_week4_SAMPLE.csv", "w",
                  newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(w3[0]))
            w.writeheader(); w.writerows(w4)
        w1f = var / "data/raw/drops/sales_week1_SAMPLE.csv"
        w1 = list(csv.DictReader(open(w1f)))
        with open(w1f, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(w1[0]))
            w.writerow(dict(w1[0], sale_id="VAR-PRICE",
                            unit_price_pkr=""))
            w.writerow(dict(w1[0], sale_id="VAR-DATE",
                            sale_date="2027-06-01"))
        r1 = subprocess.run([sys.executable, "src/load_data.py"],
                            cwd=var, capture_output=True, text=True)
        r2 = subprocess.run([sys.executable, "src/run_pipeline.py"],
                            cwd=var, capture_output=True, text=True)
        check("variant: week4 drop loads and cleans (not empty)",
              r1.returncode == 0 and r2.returncode == 0
              and "week4:" in r2.stdout
              and "0 rows in" not in r2.stdout,
              (r1.stdout + r1.stderr + r2.stdout + r2.stderr)[-400:])
        vh = json.loads((var / "outputs/run_history.json").read_text())
        check("variant: run log holds 4 completed runs",
              vh["totals"]["runs_completed"] == 4)
        cleaned1 = (var / "outputs/cleaned_week1_SAMPLE.csv").read_text()
        check("variant: blank unit price quarantined, not crashed/kept",
              "VAR-PRICE" not in cleaned1)
        check("variant: out-of-range date quarantined, not kept",
              "VAR-DATE" not in cleaned1)
        check("variant: cleaned_week4 file written with rows",
              (var / "outputs/cleaned_week4_SAMPLE.csv").exists()
              and len((var / "outputs/cleaned_week4_SAMPLE.csv")
                      .read_text().splitlines()) > 100)

    print(f"\n{len(CHECKS)} checks, {len(FAILS)} failures")
    if FAILS:
        print("FAILURES:")
        for name, detail in FAILS:
            print(f"  - {name}: {detail}")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    sys.exit(main())
