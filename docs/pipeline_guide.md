# Pipeline guide — how the cleansing automation works

**P39 Data Cleansing Automation Pack — Margalla Traders (SAMPLE)**

P35 proved the one-off cleansing service: one messy file in, one
clean file + before/after report out, with the intake spec, the
dedupe rules and the dictionary to prove it. P39 is the automated
follow-on: the same cleaning, run as a scheduled pipeline, so the
client sends a messy file every week and gets a clean one back
every week — without re-doing the setup.

## The pipeline in one picture

```
client drops the week's file
        │
        ▼
data/raw/drops/  (the watch folder — sales_week*_SAMPLE.csv)
        │
        ▼
src/run_pipeline.py  (the scheduler calls this, once a week)
   ├─ 1. read config/cleaning_rules.yaml (rules version 1.0)
   ├─ 2. SHA-256 the drop — already completed? → log
   │      skipped_duplicate, touch nothing (idempotency)
   ├─ 3. clean it (src/clean.py): dedupe → quarantine →
   │      standardise → score DQ → write the clean CSV
   └─ 4. append the run to run_history (the persistent run log)
        │
        ▼
outputs/ — cleaned_<run>_SAMPLE.csv + before/after report PDF
           + run-log workbook + run_history.json + 3 charts
        │
        ▼
data/processed/margalla.db — one database, all runs, all decisions
```

## The setup is done once

Two files, and only two, define how every run cleans:

1. **`config/cleaning_rules.yaml`** — dedupe keys (exact: all 14
   columns; fuzzy: order + canonical product + qty + price +
   amount + customer), the accepted forms per field (three date
   formats, three amount forms, four phone forms), the validation
   ranges (qty −2…10, unit price 100…100,000, amount must equal
   qty × price), the quarantine rules, the DQ definitions and the
   idempotency rule (SHA-256, skip-and-log on repeat).
2. **`data/standardisation_dictionary.csv`** — 153 rows: every
   messy spelling of every product, category and city → its
   canonical value. A value the dictionary does not know
   quarantines its row; it is never guessed, and it is added to
   the dictionary once, for every future run.

Change a rule here and every future run uses the new rule. Past
runs keep the `rules_version` they ran under (logged in
`run_history`), so an old report always explains itself.

## What a run does, in order

The order matters — each step sees only what the previous step left:

1. **Exact dedupe** — rows identical in all 14 columns: keep the
   first, remove the rest.
2. **Fuzzy dedupe** — the same sale re-typed (different casing,
   spacing, date format or sale_id): keep the first, remove the
   rest.
3. **Quarantine** — a surviving row with a blank qty or amount, an
   unparseable date, an amount that is not qty × price, a value
   outside its validation range, or a product/category/city the
   dictionary does not know: held back, listed with its reason,
   never invented.
4. **Standardise** — dictionary for product / category / city,
   whitespace stripped, ISO dates, plain numbers for qty/amount,
   canonical phones, invalid emails blanked (never invented).
   Negative qty is kept as a return (`return_flag = 1`), never
   deleted.
5. **Score** — data quality before vs after on four dimensions
   (completeness, validity, consistency, uniqueness; overall is
   the mean), with the definitions stored beside the scores.
6. **Log** — the run's row in `run_history`, the attempt in
   `run_attempts`, the clean CSV, and the rebuilt report,
   workbook, charts and `run_history.json`.

## Idempotency — the re-run proof

The runner records the SHA-256 of every drop it completes. A
re-run of the same file is logged as `skipped_duplicate`: no new
clean rows, no double-counted revenue, no second `run_history`
row. In this delivery the three drops were run twice — the second
run logged three `skipped_duplicate` attempts, the clean files
stayed byte-identical (same SHA-256), and total revenue after
cleaning stayed PKR 19,196,237.00. A scheduled job that fires
twice by accident can never double-count a week. `src/checks.py`
proves all of it.

## The run log — what the client keeps

`run_history` in the database (and `outputs/run_history.json`) is
the persistent record: one row per completed run — drop file,
file hash, rules version, rows in/clean, duplicates removed,
quarantined, defects, revenue before/after, DQ before/after,
cleaned-file hash, start and finish times. `run_attempts` records
every invocation, including the skipped ones. The workbook's Run
History sheet is the same log in Excel, with live-formula totals.

## The three SAMPLE runs

| Run | Drop | Rows in → clean | Duplicates | Quarantined | Defects | Revenue before → after | DQ before → after |
|---|---|---|---|---|---|---|---|
| week1 | 2–8 Nov 2026 | 617 → 595 | 17 | 5 | 162 | PKR 6,459,301 → 6,290,403 | 98.11% → 99.97% |
| week2 | 9–15 Nov 2026 | 634 → 616 | 14 | 4 | 129 | PKR 6,261,692 → 6,148,779 | 98.52% → 99.98% |
| week3 | 16–22 Nov 2026 | 651 → 637 | 11 | 3 | 105 | PKR 6,924,763 → 6,757,055 | 98.85% → 99.98% |
| **Total** | | **1,902 → 1,848** | **42** | **12** | **396** | **PKR 19,645,756 → 19,196,237** | **98.49% → 99.98%** |

Read it across: the drops get cleaner as the weeks pass — defects
fall 162 → 129 → 105 and the as-received DQ climbs 98.11% →
98.52% → 98.85%. That is the service working: the shop's file
improves because the same rules come back every week.

## Reproduce it (2 minutes)

```bash
pip install -r requirements.txt
python3 src/generate_data.py   # SAMPLE drops -> data/raw/drops/ (seed 39)
python3 src/load_data.py       # drops + dictionary -> margalla.db
python3 src/run_pipeline.py    # clean all 3 drops -> run log + clean CSVs
python3 src/run_pipeline.py    # run again: all 3 skipped (idempotency proof)
python3 src/build_charts.py    # 3 charts -> outputs/
python3 src/build_workbook.py  # outputs/run_log_workbook_SAMPLE.xlsx
python3 src/recalc.py          # LibreOffice recalc -> outputs/.recalc/
python3 src/build_report.py    # outputs/before_after_report_SAMPLE.pdf
python3 src/build_guide.py     # docs/pipeline_guide.pdf
python3 src/checks.py          # verification suite — expect 237 checks, 0 failures
```

To reuse it for a real client: replace `data/raw/drops/` with
their weekly files (same 14 columns), keep the rules file and the
dictionary, then re-run from `src/load_data.py` onward (skip
`src/generate_data.py` — it regenerates the SAMPLE drops and would
overwrite the client's files). The pipeline, the workbook and
the PDF rebuild themselves from the new drops. The `.db` file is
never committed; it rebuilds from the scripts. To add week 4:
drop the file in the watch folder and run the pipeline — the
rules, the dictionary and the run log carry over unchanged.

## Honest limits

- This is SAMPLE data — a fictional store, three November 2026
  weeks only, and the defect mix here is the set this sample was
  built to show. A real file has its own tables and its own defect
  mix; the scripts take the client's file as input and the
  dictionary grows with it.
- The runner holds no daemon and no clock of its own — the
  schedule is the client's cron / Task Scheduler job, two lines
  in `docs/runbook.md`. This pack simulates the scheduled runs;
  the scheduler is the client's (or the tier-3 setup's) job.
- The pipeline never invents a sale, an amount, a quantity or an
  email — a missing value is reported as missing, not filled in.
