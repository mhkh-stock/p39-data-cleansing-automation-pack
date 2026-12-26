"""P39 — build the run-log workbook (Excel, live formulas).

  outputs/run_log_workbook_SAMPLE.xlsx

Sheets:
  Summary         — live KPIs over the Run History sheet (SUM /
                    AVERAGE / MAXIFS / MINIFS / AGGREGATE — the
                    post-2007 functions are written WITH the _xlfn.
                    prefix, or LibreOffice shows #NAME? / #VALUE!;
                    see the hard-won lesson in AGENTS.md)
  Run History     — the 3 completed runs + TOTAL row (the persistent
                    run log, as the client keeps it)
  Defects by Run  — defect classes x runs, totals as live SUMs
  Defect Register — all 396 decisions, one row per defect
  Quarantine      — the 12 held-back rows, with their reasons
  Dictionary      — the 153-row standardisation dictionary
  Data Dictionary — every column, what it means

Run:  python3 src/build_workbook.py   (after src/run_pipeline.py)
Then: python3 src/recalc.py           (LibreOffice headless recalc)
"""
import csv
import json
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
DB = ROOT / "data" / "processed" / "margalla.db"

TITLE_FILL = PatternFill("solid", fgColor="1F3864")
TITLE_FONT = Font(color="FFFFFF", bold=True, size=12)
HDR_FILL = PatternFill("solid", fgColor="D9E2F3")
HDR_FONT = Font(bold=True)
MONEY = '#,##0'
MONEY2 = '#,##0.00'
PCT = '0.00%'


def title_row(ws, text, ncols):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(row=1, column=1, value=text)
    c.font = TITLE_FONT
    c.fill = TITLE_FILL
    c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26


def header_row(ws, row, headers, widths=None):
    for j, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=j, value=h)
        c.font = HDR_FONT
        c.fill = HDR_FILL
        c.alignment = Alignment(horizontal="center", vertical="center",
                                wrap_text=True)
    ws.row_dimensions[row].height = 30
    if widths:
        for j, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(j)].width = w


def main():
    with open(OUT / "run_history.json") as f:
        history = json.load(f)
    runs = history["runs"]
    totals = history["totals"]
    with open(OUT / "defects.csv", newline="") as f:
        defects = list(csv.DictReader(f))
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    quarantine = [dict(r) for r in conn.execute(
        "SELECT * FROM quarantine ORDER BY run_id, sale_id")]
    with open(ROOT / "data" / "standardisation_dictionary.csv",
              newline="") as f:
        dictionary = list(csv.DictReader(f))
    conn.close()

    wb = Workbook()

    # ---------- Run History ----------
    rh = wb.active
    rh.title = "Run History"
    cols = ["Run", "Drop file", "Rows in", "Rows clean",
            "Duplicates removed", "Quarantined", "Defects",
            "Revenue before (PKR)", "Revenue after (PKR)",
            "Duplicate revenue (PKR)", "Revenue removed %",
            "DQ before %", "DQ after %", "DQ gain (pp)", "Status"]
    widths = [10, 26, 10, 11, 13, 12, 10, 17, 17, 17, 12, 11, 11, 11, 12]
    title_row(rh, "Run History — Margalla Traders weekly cleansing runs "
                 "(SAMPLE)", len(cols))
    header_row(rh, 2, cols, widths)
    for i, r in enumerate(runs, start=3):
        rh.cell(row=i, column=1, value=r["run_id"])
        rh.cell(row=i, column=2, value=r["drop_file"])
        rh.cell(row=i, column=3, value=r["rows_in"])
        rh.cell(row=i, column=4, value=r["rows_clean"])
        rh.cell(row=i, column=5, value=r["duplicates_removed"])
        rh.cell(row=i, column=6, value=r["rows_quarantined"])
        rh.cell(row=i, column=7, value=r["total_defects"])
        rh.cell(row=i, column=8, value=r["revenue_before_pkr"])
        rh.cell(row=i, column=9, value=r["revenue_after_pkr"])
        rh.cell(row=i, column=10, value=r["duplicate_revenue_pkr"])
        rh.cell(row=i, column=11,
               value=f"=IF(H{i}=0,0,J{i}/H{i})").number_format = PCT
        rh.cell(row=i, column=12, value=r["dq_before_pct"] / 100
               ).number_format = PCT
        rh.cell(row=i, column=13, value=r["dq_after_pct"] / 100
               ).number_format = PCT
        rh.cell(row=i, column=14,
               value=f"=M{i}-L{i}").number_format = PCT
        rh.cell(row=i, column=15, value=r["status"])
        for j in (8, 9, 10):
            rh.cell(row=i, column=j).number_format = MONEY2
    t = 3 + len(runs)  # TOTAL row
    rh.cell(row=t, column=1, value="TOTAL").font = HDR_FONT
    for j, letter in ((3, "C"), (4, "D"), (5, "E"), (6, "F"), (7, "G"),
                      (8, "H"), (9, "I"), (10, "J")):
        c = rh.cell(row=t, column=j,
                   value=f"=SUM({letter}3:{letter}{t - 1})")
        c.font = HDR_FONT
        c.number_format = MONEY2 if j >= 8 else MONEY
    rh.cell(row=t, column=11,
           value=f"=IF(H{t}=0,0,J{t}/H{t})").number_format = PCT
    rh.cell(row=t, column=11).font = HDR_FONT
    rh.cell(row=t, column=12,
           value=f"=AVERAGE(L3:L{t - 1})").number_format = PCT
    rh.cell(row=t, column=12).font = HDR_FONT
    rh.cell(row=t, column=13,
           value=f"=AVERAGE(M3:M{t - 1})").number_format = PCT
    rh.cell(row=t, column=13).font = HDR_FONT
    rh.cell(row=t, column=14,
           value=f"=M{t}-L{t}").number_format = PCT
    rh.cell(row=t, column=14).font = HDR_FONT
    rh.freeze_panes = "A3"

    # ---------- Summary (live KPIs over Run History) ----------
    sm = wb.create_sheet("Summary")
    title_row(sm, "Summary — Margalla Traders cleansing pipeline, "
                  f"{len(runs)} weekly runs (SAMPLE)", 3)
    sm.column_dimensions["A"].width = 42
    sm.column_dimensions["B"].width = 22
    sm.column_dimensions["C"].width = 46
    last = 2 + len(runs)  # last run row on Run History
    kpis = [
        ("Runs completed", f"=COUNTA('Run History'!A3:A{last})",
         "Count of completed runs in the run log"),
        ("Rows received (all runs)", f"=SUM('Run History'!C3:C{last})",
         "Every row in the three weekly drops"),
        ("Rows cleaned", f"=SUM('Run History'!D3:D{last})",
         "Rows in the three clean files the client received"),
        ("Duplicates removed", f"=SUM('Run History'!E3:E{last})",
         "Sales counted twice, removed once"),
        ("Rows quarantined", f"=SUM('Run History'!F3:F{last})",
         "Held back — never invented, listed on Quarantine"),
        ("Total defects logged", f"=SUM('Run History'!G3:G{last})",
         "One register row per defect, all three runs"),
        ("Revenue as received (PKR)", f"=SUM('Run History'!H3:H{last})",
         "Duplicates counted, quarantined rows contribute nothing"),
        ("Revenue after cleaning (PKR)", f"=SUM('Run History'!I3:I{last})",
         "The clean files' revenue — the money bridge closes"),
        ("Duplicate revenue removed (PKR)", f"=SUM('Run History'!J3:J{last})",
         "Money that was the same sale counted twice"),
        ("Revenue removed %", "=IF(B8=0,0,B10/B8)",
         "Share of received revenue removed with duplicates"),
        ("Average DQ before %", f"=AVERAGE('Run History'!L3:L{last})",
         "Mean data-quality score of the drops as received"),
        ("Average DQ after %", f"=AVERAGE('Run History'!M3:M{last})",
         "Mean data-quality score of the clean files"),
        ("Best DQ after % (MAXIFS)", f'=_xlfn.MAXIFS(\'Run History\'!'
         f'M3:M{last},\'Run History\'!O3:O{last},"completed")',
         "Best single run, among completed runs only"),
        ("Cleanest revenue removed % (MINIFS)", f'=_xlfn.MINIFS('
         f'\'Run History\'!K3:K{last},\'Run History\'!O3:O{last},"completed")',
         "Cleanest single run by duplicate money"),
        ("Median DQ after % (AGGREGATE)", f'=_xlfn.AGGREGATE(12,6,'
         f'\'Run History\'!M3:M{last})',
         "Median of the three runs' after-cleaning DQ scores"),
        ("Re-runs skipped as duplicates",
         totals["runs_skipped_duplicate"],
         "Idempotency proof: re-running a drop changes nothing"),
    ]
    money_rows = {8, 9, 10}
    pct_rows = {11, 12, 13, 14, 15, 16}
    for i, (label, formula, note) in enumerate(kpis, start=2):
        sm.cell(row=i, column=1, value=label).font = Font(bold=True)
        c = sm.cell(row=i, column=2)
        if isinstance(formula, str) and formula.startswith("="):
            c.value = formula
        else:
            c.value = formula
        if i in money_rows:
            c.number_format = MONEY2
        elif i in pct_rows:
            c.number_format = PCT
        else:
            c.number_format = MONEY
        sm.cell(row=i, column=3, value=note)
    sm.cell(row=18, column=1,
           value="All KPIs are live formulas over the Run History sheet — "
                 "change a run row and this page follows.").font = Font(
                     italic=True)
    sm.merge_cells("A18:C18")

    # ---------- Defects by Run ----------
    classes = sorted({d["defect_type"] for d in defects})
    db = wb.create_sheet("Defects by Run")
    run_ids = [r["run_id"] for r in runs]
    db_cols = ["Defect class", *run_ids, "Total"]
    title_row(db, "Defects by class and run — one row per defect found "
                  "(SAMPLE)", len(db_cols))
    header_row(db, 2, db_cols, [26] + [12] * (len(db_cols) - 1))
    for i, cls in enumerate(classes, start=3):
        db.cell(row=i, column=1, value=cls)
        for j, run in enumerate(run_ids, start=2):
            db.cell(row=i, column=j, value=sum(
                1 for d in defects
                if d["defect_type"] == cls and d["run_id"] == run))
        db.cell(row=i, column=len(db_cols),
               value=f"=SUM(B{i}:{get_column_letter(len(db_cols)-1)}{i})"
               ).font = HDR_FONT
    t = 3 + len(classes)
    db.cell(row=t, column=1, value="TOTAL").font = HDR_FONT
    for j in range(2, len(db_cols) + 1):
        letter = get_column_letter(j)
        c = db.cell(row=t, column=j,
                   value=f"=SUM({letter}3:{letter}{t - 1})")
        c.font = HDR_FONT
    db.freeze_panes = "A3"

    # ---------- Defect Register ----------
    dr = wb.create_sheet("Defect Register")
    dr_cols = ["Run", "Decision", "Sale ID", "Month", "Defect class",
               "Field", "Raw value", "Clean value", "Action",
               "Revenue impact (PKR)"]
    title_row(dr, "Defect Register — every defect, by sale (SAMPLE)", 10)
    header_row(dr, 2, dr_cols,
               [10, 10, 13, 10, 20, 16, 26, 26, 30, 16])
    with open(OUT / "cleaning_decisions.csv", newline="") as f:
        decisions = list(csv.DictReader(f))
    for i, d in enumerate(decisions, start=3):
        dr.cell(row=i, column=1, value=d["run_id"])
        dr.cell(row=i, column=2, value=int(d["decision_id"]))
        dr.cell(row=i, column=3, value=d["sale_id"])
        dr.cell(row=i, column=4, value=d["month"])
        dr.cell(row=i, column=5, value=d["defect_type"])
        dr.cell(row=i, column=6, value=d["field_name"])
        dr.cell(row=i, column=7, value=d["raw_value"])
        dr.cell(row=i, column=8, value=d["clean_value"])
        dr.cell(row=i, column=9, value=d["action"])
        dr.cell(row=i, column=10,
               value=float(d["revenue_impact_pkr"])).number_format = MONEY2
    dr.freeze_panes = "A3"
    dr.auto_filter.ref = f"A2:J{2 + len(decisions)}"

    # ---------- Quarantine ----------
    qn = wb.create_sheet("Quarantine")
    q_cols = ["Run", "Sale ID", "Reason", "Sale date (as received)",
              "Order", "Customer", "Product (as received)",
              "Qty (as received)", "Amount (as received)"]
    title_row(qn, "Quarantine — rows held back, never invented (SAMPLE)", 9)
    header_row(qn, 2, q_cols,
               [10, 13, 44, 16, 16, 12, 24, 14, 16])
    for i, q in enumerate(quarantine, start=3):
        qn.cell(row=i, column=1, value=q["run_id"])
        qn.cell(row=i, column=2, value=q["sale_id"])
        qn.cell(row=i, column=3, value=q["reason"])
        qn.cell(row=i, column=4, value=q["sale_date_raw"])
        qn.cell(row=i, column=5, value=q["order_id"])
        qn.cell(row=i, column=6, value=q["customer_id"])
        qn.cell(row=i, column=7, value=q["product_raw"])
        qn.cell(row=i, column=8, value=q["qty_raw"])
        qn.cell(row=i, column=9, value=q["amount_raw"])
    qn.freeze_panes = "A3"

    # ---------- Dictionary ----------
    dc = wb.create_sheet("Dictionary")
    title_row(dc, "Standardisation dictionary — shared by all runs "
                  "(SAMPLE)", 3)
    header_row(dc, 2, ["Field", "Raw variant", "Canonical value"],
               [14, 34, 30])
    for i, d in enumerate(dictionary, start=3):
        dc.cell(row=i, column=1, value=d["field"])
        dc.cell(row=i, column=2, value=d["raw_variant"])
        dc.cell(row=i, column=3, value=d["canonical_value"])
    dc.freeze_panes = "A3"
    dc.auto_filter.ref = f"A2:C{2 + len(dictionary)}"

    # ---------- Data Dictionary ----------
    dd = wb.create_sheet("Data Dictionary")
    title_row(dd, "Data dictionary — every column in the clean files", 3)
    header_row(dd, 2, ["Column", "Type", "Meaning"], [22, 14, 70])
    dd_rows = [
        ("sale_id", "text", "Sale-line ID (WEEK1-0001 …; D-suffix = fuzzy-duplicate copy, removed)"),
        ("sale_date", "date ISO", "Sale date, always YYYY-MM-DD in the clean file"),
        ("order_id", "text", "Order the line belongs to (ORD-WEEK1-0001 …)"),
        ("customer_id", "text", "Customer (CUST-001 … CUST-400)"),
        ("customer_name", "text", "Customer name, whitespace stripped"),
        ("phone", "text", "Phone in 03XX-XXXXXXX form"),
        ("email", "text", "Email; blank when invalid or missing — never invented"),
        ("channel", "text", "Store / Online / WhatsApp"),
        ("product", "text", "Canonical product name (via the dictionary)"),
        ("category", "text", "Canonical category (via the dictionary)"),
        ("city", "text", "Canonical city (via the dictionary)"),
        ("qty", "integer", "Quantity; negative = a return (return_flag = 1)"),
        ("unit_price_pkr", "number", "Price per unit, PKR"),
        ("line_amount_pkr", "number", "Line amount, PKR (= qty x unit price)"),
        ("return_flag", "0/1", "1 = negative qty, a return kept in the file"),
        ("run_id", "text", "Which weekly run produced this row (week1/2/3)"),
    ]
    for i, (col, typ, meaning) in enumerate(dd_rows, start=3):
        dd.cell(row=i, column=1, value=col).font = Font(bold=True)
        dd.cell(row=i, column=2, value=typ)
        dd.cell(row=i, column=3, value=meaning)

    wb.active = wb["Summary"]
    wb.save(OUT / "run_log_workbook_SAMPLE.xlsx")
    print(f"wrote outputs/run_log_workbook_SAMPLE.xlsx "
          f"({len(decisions)} register rows, {len(quarantine)} quarantined, "
          f"{len(dictionary)} dictionary rows)")


if __name__ == "__main__":
    main()
