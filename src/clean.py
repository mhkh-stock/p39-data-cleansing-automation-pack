"""P39 — clean ONE weekly drop by the rules in
config/cleaning_rules.yaml and write everything that run returns.

This is P35's cleaner, lifted into the pipeline: the rules are no
longer hard-coded — dedupe keys, validation ranges and the DQ
definitions come from the config file, and every row the cleaner
touches carries the run_id, so three weekly drops live in one
database. The runner (src/run_pipeline.py) calls clean_run() once
per drop, in order, and logs the run.

Order of operations (the order matters — each step sees only what
the previous step left):
  1. EXACT dedupe — rows identical in all 14 columns: keep the
     first occurrence, remove the rest.
  2. FUZZY dedupe — same order + canonical product + qty + price +
     amount + customer, but different casing/spacing/date format/
     sale_id: keep the first, remove the rest.
  3. QUARANTINE — surviving rows with a blank qty or blank amount,
     an unparseable date, an amount that is not qty x price, or a
     value outside the validation ranges: moved to the quarantine
     table, never invented.
  4. STANDARDISE the survivors — dictionary for product / category /
     city, strip whitespace, ISO dates, plain numbers for qty/amount,
     canonical phones, invalid emails blanked (never invented).
     Negative qty is kept as a return with return_flag = 1.
  5. SCORE data quality before vs after, on four dimensions with
     definitions from the config file.
  6. Write the run's outputs: cleaned_<run>_SAMPLE.csv and the
     run's rows in clean_sales / quarantine / cleaning_decisions /
     dq_scores. The runner writes run_history + run_history.json.

Every decision is logged in cleaning_decisions (one row per
defect, named by sale_id) — the register the checks verify
against the planted list in data_manifest.json, exactly.
Usage:  python3 src/clean.py week1     (one run, for debugging)
        python3 src/run_pipeline.py    (the real entry point)
"""
import csv
import hashlib
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "margalla.db"
OUT = ROOT / "outputs"

FIELDS = ["sale_id", "sale_date", "order_id", "customer_id",
          "customer_name", "phone", "email", "channel", "product",
          "category", "city", "qty", "unit_price_pkr", "line_amount_pkr"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INT_RE = re.compile(r"^-?\d+$")
NUM_RE = re.compile(r"^-?[\d.]+$")
PHONE_RE = re.compile(r"^03\d\d-\d{7}$")


def load_rules():
    with open(ROOT / "config" / "cleaning_rules.yaml") as f:
        return yaml.safe_load(f)


def clean_run(conn, run_id, rules):
    """Clean one drop. Returns the run stats dict (no commit here —
    the runner commits once the run_history row is written too)."""
    conn.row_factory = sqlite3.Row
    staging = [dict(r) for r in conn.execute(
        "SELECT * FROM staging_messy WHERE run_id = ? ORDER BY row_no",
        (run_id,))]
    messy = {r["row_no"]: dict(r) for r in conn.execute(
        "SELECT * FROM messy_sales WHERE run_id = ?", (run_id,))}

    val = rules["validation"]
    decisions = []

    def decide(sale_id, month, dtype, field, raw, clean, action, impact=0.0):
        decisions.append({
            "sale_id": sale_id, "month": month, "defect_type": dtype,
            "field_name": field, "raw_value": str(raw),
            "clean_value": str(clean), "action": action,
            "revenue_impact_pkr": round(impact, 2)})

    # ---- 1. exact dedupe (whole-row identical) ----
    groups = defaultdict(list)
    for r in staging:
        key = tuple(r[c] for c in FIELDS)
        groups[key].append(r)
    removed = set()
    for key, rows in groups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                m = messy[dup["row_no"]]
                decide(dup["sale_id"], m["month"] or "", "exact_duplicate",
                       "(whole row)", "identical copy of the same sale_id",
                       "removed — first occurrence kept",
                       "removed — first occurrence kept",
                       m["amount_parsed"] or 0.0)

    # ---- 2. fuzzy dedupe (same sale, re-typed) ----
    survivors = [r for r in staging if r["row_no"] not in removed]
    fgroups = defaultdict(list)
    for r in survivors:
        m = messy[r["row_no"]]
        if m["qty_parsed"] is None or m["amount_parsed"] is None:
            continue
        fgroups[(m["order_id"], m["product_canonical"], m["qty_parsed"],
                 m["unit_price_parsed"], m["amount_parsed"],
                 m["customer_id"])].append(r)
    for key, rows in fgroups.items():
        if len(rows) > 1:
            for dup in rows[1:]:
                removed.add(dup["row_no"])
                m = messy[dup["row_no"]]
                orig = rows[0]["sale_id"]
                decide(dup["sale_id"], m["month"] or "", "fuzzy_duplicate",
                       "(whole row)",
                       f"same sale as {orig} (order {m['order_id']}), "
                       f"different casing/spacing",
                       "removed — first occurrence kept",
                       "removed — first occurrence kept",
                       m["amount_parsed"] or 0.0)

    survivors = [r for r in staging if r["row_no"] not in removed]

    # ---- 3. quarantine (never invent a value) ----
    clean_rows = []
    seen_sale_ids = set()
    for r in survivors:
        m = messy[r["row_no"]]
        reasons = []
        if (m["qty_parsed"] is None or m["amount_parsed"] is None
                or m["unit_price_parsed"] is None):
            missing = [c for c, v in (
                ("qty", m["qty_parsed"]),
                ("unit_price_pkr", m["unit_price_parsed"]),
                ("line_amount_pkr", m["amount_parsed"])) if v is None]
            reasons.append("missing/unparseable " + " and ".join(missing))
        if not (r["sale_id"] or "").strip():
            reasons.append("blank sale_id")
        elif r["sale_id"] in seen_sale_ids:
            reasons.append("duplicate sale_id in this drop")
        else:
            seen_sale_ids.add(r["sale_id"])
        if m["sale_date_iso"] and not (
                val["sale_date"]["earliest"] <= m["sale_date_iso"]
                <= val["sale_date"]["latest"]):
            reasons.append("sale_date outside the validation range")
        if m["date_format"] == "bad":
            reasons.append("unparseable sale_date")
        if (m["qty_parsed"] is not None and m["amount_parsed"] is not None
                and m["unit_price_parsed"] is not None
                and abs(m["amount_parsed"]
                        - m["qty_parsed"] * m["unit_price_parsed"]) > 0.01):
            reasons.append("amount is not qty x unit price")
        if m["qty_parsed"] is not None and not (
                val["qty"]["min"] <= m["qty_parsed"] <= val["qty"]["max"]):
            reasons.append("qty outside the validation range")
        if m["unit_price_parsed"] is not None and not (
                val["unit_price_pkr"]["min"] <= m["unit_price_parsed"]
                <= val["unit_price_pkr"]["max"]):
            reasons.append("unit price outside the validation range")
        if m["amount_parsed"] is not None and not (
                val["line_amount_pkr"]["min"] <= m["amount_parsed"]
                <= val["line_amount_pkr"]["max"]):
            reasons.append("amount outside the validation range")
        for field, raw, canon in (
                ("product", m["product_raw"], m["product_canonical"]),
                ("category", m["category_raw"], m["category_canonical"]),
                ("city", m["city_raw"], m["city_canonical"])):
            # load_data maps through the dictionary, falling back to
            # the raw value itself — so canon == raw AND raw not in
            # the known canonical values means the dictionary does
            # not know this value at all: quarantine, never guess.
            if canon == raw and raw not in _known_values(conn, field):
                reasons.append(f"unknown {field}: {raw!r}")
        if reasons:
            reason = "; ".join(reasons) + " — never invented"
            is_missing = any(r.startswith("missing")
                             for r in reasons)
            conn.execute(
                """INSERT INTO quarantine
                   (sale_id, run_id, row_no, reason, sale_date_raw,
                    order_id, customer_id, customer_name, product_raw,
                    category_raw, city_raw, qty_raw, unit_price_raw,
                    amount_raw)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (r["sale_id"], run_id, r["row_no"], reason,
                 r["sale_date"], r["order_id"], r["customer_id"],
                 r["customer_name"], r["product"], r["category"],
                 r["city"], r["qty"], r["unit_price_pkr"],
                 r["line_amount_pkr"]))
            decide(r["sale_id"], m["month"] or "",
                   "missing_qty_price" if is_missing
                   else "quarantined_other",
                   "qty / line_amount_pkr",
                   "; ".join(reasons),
                   "quarantined — never invented",
                   "quarantined — never invented")
            continue
        clean_rows.append(r)

    # ---- 4. standardise the survivors ----
    for r in clean_rows:
        m = messy[r["row_no"]]
        if m["product_raw"] != m["product_canonical"]:
            decide(r["sale_id"], m["month"], "product_variant", "product",
                   m["product_raw"], m["product_canonical"],
                   "rewritten to the canonical product name")
        if m["category_raw"] != m["category_canonical"]:
            decide(r["sale_id"], m["month"], "category_variant", "category",
                   m["category_raw"], m["category_canonical"],
                   "rewritten to the canonical category")
        if m["city_raw"] != m["city_canonical"]:
            decide(r["sale_id"], m["month"], "city_variant", "city",
                   m["city_raw"], m["city_canonical"],
                   "rewritten to the canonical city")
        if m["date_format"] != "iso":
            decide(r["sale_id"], m["month"], "date_format", "sale_date",
                   m["sale_date_raw"], m["sale_date_iso"],
                   "re-stored as ISO YYYY-MM-DD")
        if ("Rs." in (m["amount_raw"] or "")
                or "," in (m["amount_raw"] or "")):
            decide(r["sale_id"], m["month"], "amount_as_text",
                   "line_amount_pkr", m["amount_raw"], m["amount_parsed"],
                   "parsed to a plain number (value unchanged)")
        if not INT_RE.match((m["qty_raw"] or "").strip()):
            decide(r["sale_id"], m["month"], "qty_as_text", "qty",
                   m["qty_raw"], m["qty_parsed"],
                   "parsed to a plain integer (value unchanged)")
        if m["phone_raw"] != m["phone_canonical"]:
            decide(r["sale_id"], m["month"], "phone_format", "phone",
                   m["phone_raw"], m["phone_canonical"],
                   "reformatted to 03XX-XXXXXXX")
        if not m["email_valid"]:
            decide(r["sale_id"], m["month"], "email_invalid", "email",
                   m["email_raw"] if m["email_raw"] != "" else "(blank)",
                   "(blank)",
                   "blanked — an email is never invented")
        if m["customer_name_raw"] != m["customer_name_clean"]:
            decide(r["sale_id"], m["month"], "whitespace", "customer_name",
                   repr(m["customer_name_raw"]), m["customer_name_clean"],
                   "leading/trailing spaces stripped")
        if m["qty_parsed"] < 0:
            decide(r["sale_id"], m["month"], "negative_qty_return", "qty",
                   m["qty_raw"], m["qty_parsed"],
                   "kept as a return, flagged return_flag=1")
        email_flag = ("ok" if m["email_valid"] else "invalid_blanked")
        conn.execute(
            """INSERT INTO clean_sales
               (sale_id, run_id, sale_date, month, order_id, customer_id,
                customer_name, phone, email, channel, product, category,
                city, qty, unit_price_pkr, line_amount_pkr, return_flag,
                email_flag)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (r["sale_id"], run_id, m["sale_date_iso"], m["month"],
             r["order_id"], r["customer_id"], m["customer_name_clean"],
             m["phone_canonical"],
             m["email_raw"] if m["email_valid"] else "",
             r["channel"], m["product_canonical"],
             m["category_canonical"], m["city_canonical"],
             m["qty_parsed"], m["unit_price_parsed"],
             m["amount_parsed"], 1 if m["qty_parsed"] < 0 else 0,
             email_flag))

    decisions.sort(key=lambda d: (d["month"], d["defect_type"],
                                  d["sale_id"]))
    for i, d in enumerate(decisions, start=1):
        conn.execute(
            """INSERT INTO cleaning_decisions
               (decision_id, run_id, sale_id, month, defect_type,
                field_name, raw_value, clean_value, action,
                revenue_impact_pkr)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (i, run_id, d["sale_id"], d["month"], d["defect_type"],
             d["field_name"], d["raw_value"], d["clean_value"],
             d["action"], d["revenue_impact_pkr"]))

    # ---- 5. data-quality scores, before vs after ----
    def pct(part, whole):
        return round(100.0 * part / whole, 2) if whole else 100.0

    blanks_before = sum(1 for r in staging for c in FIELDS
                        if (r[c] or "").strip() == "")
    total_before = len(staging) * len(FIELDS)
    clean_db = [dict(x) for x in conn.execute(
        "SELECT * FROM clean_sales WHERE run_id = ?", (run_id,))]
    blanks_after = sum(1 for r in clean_db if (r["email"] or "") == "")
    total_after = len(clean_db) * len(FIELDS)
    comp_before = pct(total_before - blanks_before, total_before)
    comp_after = pct(total_after - blanks_after, total_after)

    def validity_failures(rows, getter):
        fails, checked = 0, 0
        for r in rows:
            for col, ok in getter(r):
                if col is None or str(col).strip() == "":
                    continue
                checked += 1
                if not ok:
                    fails += 1
        return fails, checked

    def messy_checks(m):
        return [
            (m["qty_raw"], bool(INT_RE.match((m["qty_raw"] or "").strip()))),
            (m["amount_raw"],
             bool(NUM_RE.match((m["amount_raw"] or "").strip()))),
            (m["email_raw"],
             True if (m["email_raw"] or "").strip() == ""
             else bool(EMAIL_RE.match((m["email_raw"] or "").strip()))),
            (m["phone_raw"],
             bool(PHONE_RE.match((m["phone_raw"] or "").strip()))),
            (m["sale_date_raw"], m["date_format"] != "bad"),
        ]

    fails_b, checked_b = validity_failures(
        messy.values(), lambda m: messy_checks(m))
    val_before = pct(checked_b - fails_b, checked_b)

    def clean_checks(r):
        return [
            (str(r["qty"]), bool(INT_RE.match(str(r["qty"])))),
            (str(r["line_amount_pkr"]),
             bool(NUM_RE.match(str(r["line_amount_pkr"])))),
            (r["email"], True if (r["email"] or "") == ""
             else bool(EMAIL_RE.match(r["email"]))),
            (r["phone"], bool(PHONE_RE.match(r["phone"]))),
            (r["sale_date"], True),
        ]

    fails_a, checked_a = validity_failures(
        clean_db, lambda r: clean_checks(r))
    val_after = pct(checked_a - fails_a, checked_a)

    cons_fail_b = sum(
        1 for m in messy.values()
        for raw, canon in ((m["product_raw"], m["product_canonical"]),
                           (m["category_raw"], m["category_canonical"]),
                           (m["city_raw"], m["city_canonical"]),
                           (m["customer_name_raw"],
                            m["customer_name_clean"]))
        if raw != canon)
    cons_before = pct(len(messy) * 4 - cons_fail_b, len(messy) * 4)
    cons_fail_a = sum(
        1 for r in clean_db
        for field in ("product", "category", "city")
        if r[field] not in _known_values(conn, field))
    cons_after = pct(len(clean_db) * 3 - cons_fail_a,
                     len(clean_db) * 3) if clean_db else 100.0

    n_dup = sum(1 for d in decisions
                if d["defect_type"] in ("exact_duplicate",
                                        "fuzzy_duplicate"))
    uniq_before = pct(len(staging) - n_dup, len(staging))
    clean_ids = [r["sale_id"] for r in clean_db]
    uniq_after = pct(len(set(clean_ids)), len(clean_ids))

    dq_defs = rules["data_quality"]["dimensions"]
    dq = {
        "completeness": (comp_before, comp_after),
        "validity": (val_before, val_after),
        "consistency": (cons_before, cons_after),
        "uniqueness": (uniq_before, uniq_after),
    }
    overall_before = round(sum(v[0] for v in dq.values()) / 4, 2)
    overall_after = round(sum(v[1] for v in dq.values()) / 4, 2)
    for dim, (b, a) in dq.items():
        conn.execute(
            "INSERT INTO dq_scores (run_id, dimension, before_pct, "
            "after_pct, definition) VALUES (?, ?, ?, ?, ?)",
            (run_id, dim, b, a, dq_defs[dim]))
    conn.execute(
        "INSERT INTO dq_scores (run_id, dimension, before_pct, after_pct,"
        " definition) VALUES (?, 'overall', ?, ?, ?)",
        (run_id, overall_before, overall_after,
         rules["data_quality"]["overall"]))

    # ---- 6. the run's clean file ----
    by_class = Counter(d["defect_type"] for d in decisions)
    rev_before = round(sum(m["amount_parsed"] or 0.0
                           for m in messy.values()), 2)
    rev_after = round(sum(r["line_amount_pkr"] for r in clean_db), 2)
    dup_rev = round(sum(d["revenue_impact_pkr"] for d in decisions
                        if d["defect_type"] in ("exact_duplicate",
                                                "fuzzy_duplicate")), 2)
    n_returns = sum(1 for r in clean_db if r["return_flag"] == 1)
    n_quar = len([r for r in staging
                  if r["row_no"] not in {x["row_no"] for x in clean_rows}
                  and r["row_no"] not in removed])

    OUT.mkdir(parents=True, exist_ok=True)
    clean_fields = ["sale_id", "sale_date", "order_id", "customer_id",
                    "customer_name", "phone", "email", "channel",
                    "product", "category", "city", "qty",
                    "unit_price_pkr", "line_amount_pkr", "return_flag"]
    clean_path = OUT / f"cleaned_{run_id}_SAMPLE.csv"
    with open(clean_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=clean_fields)
        w.writeheader()
        for r in sorted(clean_db,
                        key=lambda x: (x["sale_date"], x["sale_id"])):
            w.writerow({c: r[c] for c in clean_fields})
    clean_hash = hashlib.sha256(clean_path.read_bytes()).hexdigest()

    return {
        "run_id": run_id,
        "rows_in": len(staging),
        "rows_clean": len(clean_db),
        "rows_quarantined": n_quar,
        "duplicates_removed": n_dup,
        "exact_duplicate": by_class.get("exact_duplicate", 0),
        "fuzzy_duplicate": by_class.get("fuzzy_duplicate", 0),
        "total_defects": len(decisions),
        "defects_by_class": dict(sorted(by_class.items())),
        "returns_kept": n_returns,
        "revenue_before_pkr": rev_before,
        "revenue_after_pkr": rev_after,
        "duplicate_revenue_pkr": dup_rev,
        "dq_before_pct": overall_before,
        "dq_after_pct": overall_after,
        "dq_by_dimension": {dim: {"before_pct": b, "after_pct": a}
                            for dim, (b, a) in dq.items()},
        "cleaned_file_sha256": clean_hash,
    }


_KNOWN_CACHE = {}


def _known_values(conn, field):
    """Canonical values the dictionary knows for a field (cache)."""
    if field not in _KNOWN_CACHE:
        _KNOWN_CACHE[field] = {
            r[0] for r in conn.execute(
                "SELECT canonical_value FROM std_dictionary WHERE field = ?",
                (field,))}
    return _KNOWN_CACHE[field]


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"week\d+", sys.argv[1]):
        print("usage: python3 src/clean.py <weekN>")
        print("       (the real entry point is src/run_pipeline.py)")
        sys.exit(2)
    rules = load_rules()
    conn = sqlite3.connect(DB)
    try:
        stats = clean_run(conn, sys.argv[1], rules)
        conn.commit()
    finally:
        conn.close()
    print(f"{stats['run_id']}: {stats['rows_in']} rows in -> "
          f"{stats['rows_clean']} clean "
          f"(+ {stats['duplicates_removed']} duplicates removed, "
          f"{stats['rows_quarantined']} quarantined)")
    print(f"defects logged: {stats['total_defects']} "
          f"({stats['defects_by_class']})")
    print(f"revenue before PKR {stats['revenue_before_pkr']:,.2f} | after "
          f"PKR {stats['revenue_after_pkr']:,.2f} | duplicates "
          f"PKR {stats['duplicate_revenue_pkr']:,.2f}")
    print(f"DQ overall: {stats['dq_before_pct']}% -> "
          f"{stats['dq_after_pct']}%")


if __name__ == "__main__":
    sys.exit(main())
