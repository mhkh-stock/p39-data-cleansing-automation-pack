# P39 — Data Cleansing Automation Pack: Full Documentation

I am Muhammad Hashir. I built this project as a sample delivery for a service I offer shops and small retailers: send me the messy sales file every week, and I send a
clean one back every week, with every change named and the same rules applied each time.

This document explains the whole project in order. It covers the problem, the data, the pipeline, the database, the cleaning logic, the outputs, the checks, the
results, and the limits. Every number in this document comes from the code or the data in this repo. I checked each number before writing it.

One warning first, because it matters. Margalla Traders is not a real shop. The customers, the products, and the 1,902 sale lines are synthetic SAMPLE data. I generated
them in this repo with a fixed seed, 39. The files carry the `_SAMPLE` label for that reason. The pipeline is the real product here. The rules file, the dictionary, the
runner, the run log, and the before/after report are built to run on a client's real weekly file. The 396 defects in the sample were planted on purpose. They exist so
the pipeline can be proven against them, row for row. It re-found exactly those 396, no more, no fewer.

## 1. Overview

This project is a weekly data cleansing pipeline. A shop types its sales into a spreadsheet every day. Once a week it drops that file in a watch folder. The pipeline
cleans it and returns a clean file, a before/after report, and a run-log entry that proves what changed.

The setup is done once. Two files define how every run cleans:

- `config/cleaning_rules.yaml` — the rules, version 1.0. It holds the watch folder and file pattern, the dedupe keys, the accepted forms per field, the validation
  ranges, the quarantine rules, the data-quality definitions, and the idempotency rule.
- `data/standardisation_dictionary.csv` — 153 rows. Every messy spelling of every product, category, and city maps to one canonical value.

After that, a new week is a new file in the watch folder. Nothing else changes. The runner, `src/run_pipeline.py`, is the file a scheduler calls once a week. It scans
the watch folder, checks the run log first, cleans any new drop, writes the clean CSV, and appends the run to the persistent run log.

The sample delivery covers three weekly drops for the fictional Margalla Traders, Islamabad, from 2 to 22 November 2026. In total, 1,902 rows came in and 1,848 clean
rows went back. I removed 42 duplicate rows and quarantined 12 rows. Revenue as received was PKR 19,645,756. Revenue after cleaning was PKR 19,196,237. The difference,
PKR 449,519, was the same sales counted twice.

This pack is the automated follow-on to my earlier cleansing work. P2 cleaned a file once. P13 audited one. P35 proved the one-off service: one messy file in, one clean
file and a before/after report out. P39 runs that service as a scheduled pipeline, so the setup is never re-done.

The tools are plain on purpose:

- Python 3.12 for generation, loading, cleaning, charts, workbook, report, and checks. No pandas.
- SQL on SQLite, through Python's built-in `sqlite3` module. The run log and all decisions live in one database file.
- PyYAML for the rules file. `openpyxl` for the workbook. `reportlab` for the PDFs. `matplotlib` and `numpy` for the charts. All five are pinned in `requirements.txt`.
- LibreOffice, headless, only to recalculate the workbook formulas so the checks can read the calculated values.

There is no server and no paid service in this project. Everything runs locally from the repo. The runner holds no daemon and no clock of its own. The schedule is the
client's cron job or Task Scheduler task. Section 12 states this limit plainly.

## 2. Business problem

A shop that types its sales by hand does not want a lecture on data quality. It wants the file back clean every week. It wants every change named, so it can trust the
clean file. And it wants the same rules applied next week without re-explaining anything.

The real question behind this pack is the one in the README: "Send us the messy file every week, get a clean one back every week."

That question breaks into smaller ones. What counts as the same sale twice? Which spellings mean the same product? Which values can be fixed by a rule, and which ones
must never be guessed? How much money was double-counted? Is this week's file cleaner than last week's? And what happens if the scheduled job fires twice by accident?

Each part of the pack answers one of those questions:

| Question | Answered by |
|---|---|
| What counts as the same sale twice? | Exact and fuzzy dedupe in `src/clean.py`, keys in the rules file |
| Which spellings mean the same thing? | The 153-row standardisation dictionary |
| What must never be guessed? | The quarantine rules — missing qty or amount is held back, never filled in |
| How much money was double-counted? | The money bridge: revenue before, duplicate revenue, revenue after |
| Is the file getting cleaner? | The run log and the data-quality score, per run, before vs after |
| What if the job fires twice? | Idempotency: a completed file's SHA-256 is skipped and logged |
| Can I see every change? | The defect register: one row per defect, named by `sale_id` |

A one-off clean does not answer these questions for next week. The shop sends a new file, the same defects come back, and the setup work starts again. This pack does
the setup once and keeps the proof in one place, week after week.

## 3. What it delivers

The delivery is three clean files, one report, one workbook, and one machine-readable run log. The headline numbers are:

- 1,902 rows in, 1,848 clean rows out. That is 595 + 616 + 637.
- 42 duplicates removed: 30 exact copies and 12 fuzzy re-typed copies.
- 12 rows quarantined, 5 + 4 + 3, each listed with its reason.
- 396 defects logged in total: 162 in week 1, 129 in week 2, 105 in week 3. Every defect is named by `sale_id` and run.
- Revenue PKR 19,645,756 as received, PKR 19,196,237 after cleaning. The PKR 449,519 removed is 2.29% of the received revenue. The bridge closes to the rupee: before
  minus duplicates equals after.
- Data-quality score 98.49% to 99.98% on average across the three runs. The files arrive cleaner each week: as-received DQ rises 98.11%, then 98.52%, then 98.85%.
- 9 returns kept, worth PKR -90,068. Negative qty is a return. I flag it with `return_flag = 1` and keep it. Deleting returns would overstate revenue by PKR 90,068.
- 15 emails arrived blank and stay blank. Four more arrived malformed and were blanked. So 19 clean rows have a blank email. I never invent a customer's email.
- Idempotency proven: I ran all three drops a second time. All three were logged `skipped_duplicate`. The clean files stayed byte-identical and revenue did not move.

The files the client receives are:

- `outputs/cleaned_week1_SAMPLE.csv` (595 lines), `outputs/cleaned_week2_SAMPLE.csv` (616 lines), and `outputs/cleaned_week3_SAMPLE.csv` (637 lines). Canonical
  spellings, ISO dates, plain numbers, plus a `return_flag` column.
- `outputs/before_after_report_SAMPLE.pdf` — the 4-page before/after report. The result, the run table, the money bridge, defects by class, DQ by dimension, quarantine
  and returns, the idempotency proof, and how the service runs.
- `outputs/run_log_workbook_SAMPLE.xlsx` — 7 sheets: Summary with live KPIs, Run History, Defects by Run, Defect Register (396 rows), Quarantine (12 rows), Dictionary
  (153 rows), and Data Dictionary.
- `outputs/run_history.json` — the machine-readable run log: 3 completed runs, 6 attempts, the run summary, the DQ scores, and the totals.
- `outputs/defects.csv` and `outputs/cleaning_decisions.csv` — one row per defect, all runs, named by `sale_id`.
- Three charts: defects by type, DQ trend, and revenue before/after.

Behind the delivery sit the reusable parts: the rules file, the dictionary, the runner, four SQL audit queries the client keeps, a pipeline guide, and a runbook for the
weekly rhythm. A verification suite, `src/checks.py`, runs 237 checks with 0 failures. Section 9 explains what each group proves.

## 4. Data

All data in this repo is synthetic SAMPLE data. Margalla Traders is a fictional general store in Islamabad. I generated the three drops with `src/generate_data.py`,
seed 39. Re-running the generator regenerates byte-identical files. I verified that in a clean copy.

The three drops land in the watch folder, `data/raw/drops/`:

| File | Period | Rows | Base sale lines | Duplicates added |
|---|---|---|---|---|
| `sales_week1_SAMPLE.csv` | 2–8 Nov 2026 | 617 | 600 | 17 |
| `sales_week2_SAMPLE.csv` | 9–15 Nov 2026 | 634 | 620 | 14 |
| `sales_week3_SAMPLE.csv` | 16–22 Nov 2026 | 651 | 640 | 11 |
| Total | 2–22 Nov 2026 | 1,902 | 1,860 | 42 |

One row is one sale line. An order can hold 1 to 3 lines. The clean files hold 1,116 distinct orders and 376 distinct customers, from a generated pool of 400 customers
(`CUST-001` to `CUST-400`). The clean files hold 2,871 units in total, counting returns as negative.

Every drop has the same 14 columns, in the same order:

| Column | As received | After cleaning |
|---|---|---|
| `sale_id` | Text, `WEEK1-0001` and so on; `WEEK1-D001` marks a fuzzy-duplicate copy | Unchanged |
| `sale_date` | ISO, `DD/MM/YYYY`, or `12 Jan 2026` | Always ISO `YYYY-MM-DD` |
| `order_id` | Text, `ORD-WEEK1-0001` and so on | Unchanged |
| `customer_id` | Text, `CUST-001` to `CUST-400` | Unchanged |
| `customer_name` | Sometimes with leading or trailing spaces | Stripped |
| `phone` | One of four forms (see section 7) | `03XX-XXXXXXX` |
| `email` | Blank or malformed on the planted defects | Blank when invalid; never invented |
| `channel` | Store, Online, or WhatsApp | Unchanged |
| `product` | Sometimes a non-canonical spelling | Canonical, via the dictionary |
| `category` | Sometimes a non-canonical spelling | Canonical, via the dictionary |
| `city` | Sometimes a non-canonical spelling | Canonical, via the dictionary |
| `qty` | Plain, `2 pcs`, or blank; negative means a return | Plain integer |
| `unit_price_pkr` | Price per unit, PKR | Plain number |
| `line_amount_pkr` | Plain, `1,500`, or `Rs. 1,500`; blank on quarantined rows | Plain number |

The clean files add one column, `return_flag`, so they have 15 columns. Rows are sorted by sale date, then `sale_id`. Amounts are written as plain numbers, for example
`3995.0`.

The catalogue behind the sample is small and fixed. There are 25 products in 5 categories: Groceries, Electronics, Home & Kitchen, Clothing, and Beauty & Care. There
are 5 cities: Islamabad, Rawalpindi, Lahore, Peshawar, and Karachi. There are 3 channels: Store, Online, and WhatsApp. In the clean files, Store holds 965 lines, Online
583, and WhatsApp 300. Islamabad holds 785 lines, Rawalpindi 422, Lahore 245, Peshawar 218, and Karachi 178.

The generator plants the defects on purpose. Field-level defects sit on disjoint rows. Duplicates are copied from rows with no field defect. So every planted defect can
be re-found on its own. The planted list is written to `data/raw/data_manifest.json`, per week. That manifest is the contract the checks verify against. The defect
counts fall each week by design: 162, then 129, then 105. That is why the as-received DQ score climbs. In a real delivery, that trend would be the client's file
improving. In this sample, I built the trend in. Section 12 says this again, because it matters.

The shared setup data is the dictionary. It has 153 rows: 111 product rows, 22 category rows, and 20 city rows. Of those, 35 rows are the canonical values themselves
(25 products, 5 categories, 5 cities) and 118 rows are accepted variants. A human-readable copy sits in `docs/standardisation_dictionary.md`. The generator writes both
from the same source, so they cannot disagree.

## 5. Architecture / pipeline

The pipeline has six stages. Each stage reads what the stage before it wrote. No stage re-does the setup.

```
generate (SAMPLE only) -> load -> run pipeline -> charts
                       -> workbook -> recalc -> report + guide
                       -> checks
```

Stage by stage:

1. Generate. `src/generate_data.py` writes the three SAMPLE drops, the manifest, the dictionary CSV, and the dictionary document. This stage exists only for the sample.
   A real client file replaces the drops. Section 10 and section 12 warn about this step: run over a client's files, it overwrites them.
2. Load. `src/load_data.py` builds `data/processed/margalla.db` from scratch. It runs `data/schema.sql`, loads the dictionary into `std_dictionary`, loads each drop
   verbatim into `staging_messy`, builds the parsed view `messy_sales`, and runs the first three SQL audit files. Parsing happens here. Cleaning does not. The loader
   discovers drops by the `sales_week*_SAMPLE.csv` pattern, in week order, so week 10 sorts after week 9. It checks the 14 column names and their order, and stops with
   a clear error if they differ.
3. Run. `src/run_pipeline.py` is the scheduler's job. It reads the rules file, scans the watch folder in week order, and for each drop checks the run log first. If the
   file's SHA-256 already completed, it logs a `skipped_duplicate` attempt and touches nothing. Otherwise it calls `clean_run()` in `src/clean.py`, writes the clean
   CSV, appends the run to `run_history`, and logs the attempt. After all drops, it builds `sql/04_run_summary.sql` and writes `outputs/run_history.json`,
   `outputs/defects.csv`, and `outputs/cleaning_decisions.csv`.
4. Clean, inside each run. `src/clean.py` works in a fixed order: exact dedupe, fuzzy dedupe, quarantine, standardise, score. The order matters. Each step sees only
   what the previous step left. Section 7 gives the rules for each step.
5. Present. `src/build_charts.py` reads `run_history.json` and `defects.csv` and writes the three charts. `src/build_workbook.py` reads the JSON, the defect files, the
   quarantine table, and the dictionary, and writes the workbook. `src/recalc.py` recalculates the workbook in LibreOffice, headless, into `outputs/.recalc/`.
   `src/build_report.py` reads the JSON, the database, and the charts, and writes the 4-page report PDF. `src/build_guide.py` renders `docs/pipeline_guide.md` as a PDF.
6. Verify. `src/checks.py` recomputes the pipeline from the raw drops and the manifest, and compares the result with the database, the recalculated workbook, the report
   PDF, and the JSON.

One point needs care. The runner itself writes the clean CSVs, the defect files, and `run_history.json`. It does not rebuild the charts, the workbook, or the report.
Those are separate build steps, listed in section 10. The runbook's weekly rhythm table says the pipeline rebuilds them at 09:05. In the code as delivered, that rebuild
is the build steps run after the runner. I state it here so nobody schedules the runner alone and expects a fresh report.

The database file is never committed. It rebuilds from the scripts. The `.recalc` copy is also a local verification artefact, not a deliverable. The `.gitignore`
excludes both.

## 6. Database design

One SQLite database, `data/processed/margalla.db`, holds all three runs. Every row carries a `run_id` — `week1`, `week2`, or `week3` — so the run log is a query, not a
folder of files. The schema is in `data/schema.sql`. The built database holds 14 tables:

| Table | Rows | What it holds |
|---|---|---|
| `run_history` | 3 | The persistent run log: one row per completed run |
| `run_attempts` | 6 | Every invocation, including skipped re-runs |
| `staging_messy` | 1,902 | The three drops verbatim, all text, as received |
| `std_dictionary` | 153 | The standardisation dictionary, shared by all runs |
| `messy_sales` | 1,902 | Parsed view: raw and canonical side by side, with flags |
| `clean_sales` | 1,848 | The clean rows, per run |
| `quarantine` | 12 | Held-back rows, with their reasons |
| `cleaning_decisions` | 396 | One row per defect: raw value, clean value, action, revenue impact |
| `dq_scores` | 15 | Four dimensions plus overall, per run, with definitions |
| `duplicate_candidates_exact` | 30 | SQL audit: exact-duplicate groups |
| `duplicate_candidates_fuzzy` | 42 | SQL audit: fuzzy-duplicate groups, exact included |
| `standardisation_audit` | 27 | SQL audit: non-canonical counts, 9 fields × 3 runs |
| `completeness` | 42 | SQL audit: blank counts, 14 columns × 3 runs |
| `run_summary` | 4 | SQL summary: 3 run rows plus a TOTAL row |

The keys are simple and honest:

- `run_history` has primary key `run_id`. It stores the drop file name, the file's SHA-256, the rules version, the status, rows in, rows clean, duplicates removed, rows
  quarantined, total defects, revenue before, after, and duplicate revenue, DQ before and after, the cleaned file's SHA-256, and start and finish times.
- `run_attempts` has primary key `attempt_id`. It stores the run, the file, its hash, the outcome (`cleaned` or `skipped_duplicate`), a note, and the time. This table
  is the idempotency proof.
- `staging_messy` and `messy_sales` have primary key (`run_id`, `row_no`). `row_no` is the 1-based line in its drop file. The same `row_no` joins the verbatim row to
  its parsed row.
- `std_dictionary` has primary key (`field`, `raw_variant`). One messy spelling maps to one canonical value.
- `clean_sales` and `quarantine` have primary key (`run_id`, `sale_id`). The same `sale_id` in two different weeks is two different rows. Dedupe works inside one run,
  not across weeks.
- `cleaning_decisions` has primary key (`run_id`, `decision_id`). Decisions are numbered per run, sorted by month, defect type, and `sale_id`.
- `dq_scores` has primary key (`run_id`, `dimension`). The definition text is stored beside each score, so a score always explains itself.

There are no foreign keys. The schema declares primary keys only. Integrity comes from the loader's column check, the cleaner's validation, and the checks suite. The
four SQL audit tables are built with `CREATE TABLE ... AS SELECT`, so they carry no keys at all. They are read-only audit views, rebuilt on each load or run.

`messy_sales` deserves one more line, because the cleaner reads it. For each row it keeps the raw value and the parsed or canonical value side by side: `sale_date_raw`
with `sale_date_iso`, `month`, and `date_format`; `phone_raw` with `phone_canonical`; `email_raw` with `email_valid`; product, category, and city raw with canonical;
and qty, unit price, and amount raw with parsed numbers. A value the dictionary does not know keeps its raw form as its canonical form at load time. The cleaner then
spots it and quarantines the row. Nothing is guessed at load time.

## 7. Transformation & analysis logic

### Parsing, at load time

The loader parses. It does not clean and it does not dedupe.

- Dates: three formats are accepted — `%Y-%m-%d`, `%d/%m/%Y`, and `%d %b %Y`. Each parses to the same ISO date. The format is flagged as `iso`, `dmy`, `dmon`, or `bad`.
  It is never silently normalised away. In the sample, 0 dates are unparseable.
- Amounts: `Rs. 1,500`, `1,500`, and `1500` all parse to the same number. A blank parses to nothing. The text form stays in the raw column and is flagged by the SQL
  audit.
- Quantities: `2 pcs`, `2`, and `-2` parse to integers. A blank, or anything else, parses to nothing. Negative qty parses as-is. It is a return, flagged later, never
  deleted here.
- Phones: four forms are accepted — `03012345678`, `+92 301 2345678`, `0301 2345678`, and `0301.2345678`. Each canonicalises to `03XX-XXXXXXX`. A phone that fits none
  of these keeps its raw form. The cleaner does not quarantine it. Section 12 notes this.
- Emails: `email_valid` is 1 only when the address matches `^[^@\s]+@[^@\s]+\.[^@\s]+$`. A blank email is missing, not valid.
- Product, category, city: the canonical form comes from the dictionary, by exact match. There is no fuzzy matching and no guessing. A new casing that is not in the
  dictionary is an unknown value, and its row quarantines.

### Cleaning, per run, in order

1. Exact dedupe. Rows identical in all 14 columns form a group. I keep the first occurrence and remove the rest. Sample result: 30 exact duplicates removed, 12 + 10 +
   8.
2. Fuzzy dedupe. The same sale re-typed: same `order_id`, same canonical product, same parsed qty, unit price, and amount, and same `customer_id`, but different casing,
   spacing, date format, or `sale_id`. I keep the first and remove the rest. Rows with blank qty or amount do not enter this net. Sample result: 12 fuzzy duplicates
   removed, 5 + 4 + 3. The key does not include the date or the channel. Section 12 states what that can wrongly remove.
3. Quarantine. A surviving row is held back, with its reason, when any of these is true: qty, unit price, or amount is missing or unparseable; `sale_id` is blank or
   repeated inside the drop; the date is unparseable or outside 2026-01-01 to 2026-12-31; the amount is not qty × unit price, within 0.01; qty is outside -2 to 10; unit
   price is outside 100 to 100,000; amount is outside -200,000 to 500,000; or product, category, or city is unknown to the dictionary. The validation ranges come from
   the rules file. Sample result: 12 rows quarantined, all for missing qty and amount. A quarantined row is never filled in.
4. Standardise the survivors. Product, category, and city take their canonical spellings. Customer name whitespace is stripped. Dates are stored as ISO. Qty and amount
   become plain numbers. Phones take the `03XX-XXXXXXX` form. An invalid or blank email becomes blank, with `email_flag = invalid_blanked`. Negative qty stays, with
   `return_flag = 1`. Each change is logged as one decision.
5. Score. Data quality is scored before vs after, on four dimensions. The definitions come from the rules file and are stored in `dq_scores`. Completeness: 1 − blank
   fields / all fields. Validity: 1 − non-blank values failing their strict format / non-blank values checked. Checked: qty a plain integer, amount a plain number,
   email matching the pattern, phone `03XX-XXXXXXX`, date parseable. Consistency: 1 − values differing from their canonical form / values checked. Before cleaning,
   product, category, city, and customer name are checked. After cleaning, product, category, and city are checked against the known canonical values. Uniqueness: 1 −
   duplicate rows / all rows, before cleaning. After cleaning, distinct `sale_id` values over clean rows. Overall: the mean of the four dimensions. Scores are rounded
   to 2 decimals. The overall is the mean of the four rounded dimension scores.
6. Write the run's outputs. The clean CSV, sorted by date and `sale_id`, and the run's rows in `clean_sales`, `quarantine`, `cleaning_decisions`, and `dq_scores`. The
   runner then writes the `run_history` row and commits.

Every defect becomes one row in `cleaning_decisions`, named by `sale_id`, with the field, the raw value, the clean value, the action, and the revenue impact. Only
duplicate removals carry a revenue impact. That is what makes the money bridge exact: revenue before minus duplicate revenue equals revenue after, per run and in total.
Quarantined rows in the sample have blank amounts, so they contribute nothing to revenue before. Section 12 states when that bridge would not close so neatly.

### The SQL audit queries

Four SQL files sit in `sql/`. The client keeps them:

- `01_duplicate_candidates.sql` builds two tables. Exact groups come from grouping `staging_messy` on all 14 columns. Fuzzy groups come from grouping `messy_sales` on
  the parsed dedupe key. The exact groups are a subset of the fuzzy groups, because an exact copy also matches on the parsed key. Sample result: 30 exact groups and 42
  fuzzy groups. The cleaner applies the same two nets in Python.
- `02_standardisation_audit.sql` counts, per field and per run, how much of the drop as received is already canonical. It counts the file, duplicates included. So its
  product, date, and amount counts run higher than the planted defect counts, because each fuzzy duplicate carries a variant product, a `DD/MM/YYYY` date, and an `Rs.
  1,500` amount. The cleaner counts defects on surviving rows only, after dedupe. Both counts are right. They count different things, and the file header says so.
- `03_completeness.sql` counts blanks per column and per run, on the drops as received. In the sample, blank qty is 5, 4, and 3, which matches the planted missing rows.
  Blank email is 5 per week.
- `04_run_summary.sql` builds `run_summary`: per run plus a TOTAL row, with revenue removed percent and DQ gain in percentage points. The TOTAL DQ figures are averages
  of the three runs. The runner builds this table after all runs complete.

### The workbook formulas

The workbook's Summary sheet holds 16 KPI rows. Fifteen are live formulas over the Run History sheet. One, re-runs skipped, is a value written by the builder. The
formulas use SUM, AVERAGE, and COUNTA, plus three post-2007 functions written with the `_xlfn.` prefix, or LibreOffice shows an error: MAXIFS for the best DQ after
among completed runs, MINIFS over revenue removed percent, and AGGREGATE function 12 for the median DQ after. The Run History TOTAL row and the Defects by Run totals
are also live SUM formulas. The register, quarantine, and dictionary sheets hold values. Section 8 lists each sheet. Section 12 notes one wrong label: the MINIFS row is
titled "Worst revenue removed %", but MIN returns the smallest percent, which is the cleanest run by duplicate money, not the worst.

## 8. Outputs

Every output file, and what it shows:

| File | What it shows |
|---|---|
| `outputs/cleaned_week1_SAMPLE.csv` | Week 1 clean file, 595 lines plus header, 15 columns |
| `outputs/cleaned_week2_SAMPLE.csv` | Week 2 clean file, 616 lines plus header |
| `outputs/cleaned_week3_SAMPLE.csv` | Week 3 clean file, 637 lines plus header |
| `outputs/before_after_report_SAMPLE.pdf` | 4-page A4 before/after report, the client deliverable |
| `outputs/run_log_workbook_SAMPLE.xlsx` | 7-sheet run-log workbook with live Summary KPIs |
| `outputs/run_history.json` | Machine-readable run log: runs, summary, DQ scores, attempts, totals |
| `outputs/defects.csv` | 396 defect rows: run, type, sale, month, field, raw, clean, action, impact |
| `outputs/cleaning_decisions.csv` | The same 396 decisions, with decision numbers per run |
| `outputs/defects_by_type.png` | Stacked bars: defects by grouped class, per run |
| `outputs/dq_trend.png` | DQ score before vs after, per run |
| `outputs/revenue_before_after.png` | Revenue before vs after, per run, PKR millions |
| `docs/pipeline_guide.pdf` | The pipeline guide as a 4-page A4 PDF |
| `data/processed/margalla.db` | The built database. Local only, never committed |
| `outputs/.recalc/run_log_workbook_SAMPLE.xlsx` | LibreOffice-recalculated workbook. Local only |

The report PDF is built by `src/build_report.py`. Every number in it is read from `run_history.json` and the database. Nothing is typed. It holds the result in one
line, what the pack is, the run table, the money bridge, the revenue and DQ charts, defects by grouped class, the defects chart, DQ by dimension per run with
definitions, quarantine and returns with the quarantine table, the idempotency proof, how the weekly service runs, honest limits, and next steps. One wording point: the
report's first paragraph gives DQ from the first run's before score to the last run's after score, 98.11% to 99.98%. The average figures used elsewhere are 98.49% to
99.98%. Both are true. They measure different things.

The workbook sheets are:

- Summary: 16 KPI rows over Run History. Runs completed 3, rows received 1,902, rows cleaned 1,848, duplicates removed 42, quarantined 12, defects 396, revenue as
  received PKR 19,645,756, revenue after PKR 19,196,237, duplicate revenue PKR 449,519, revenue removed 2.29%, average DQ before 98.49%, average DQ after 99.98%, best
  DQ after 99.98%, median DQ after 99.98%, re-runs skipped 3. The formula ranges cover rows 3 to 5 of Run History, the three runs as built. A fourth run needs a
  workbook rebuild, which the builder does from the run log each time.
- Run History: the 3 completed runs plus a TOTAL row, 15 columns. Revenue removed percent and DQ gain are formulas. The TOTAL row sums the counts and money, and
  averages the DQ percents.
- Defects by Run: 13 defect classes by 3 runs. The class counts are values counted by the builder. Row and column totals are live SUM formulas. The grand total is 396.
- Defect Register: all 396 decisions, 10 columns, with a filter.
- Quarantine: the 12 held-back rows with reasons.
- Dictionary: the 153 dictionary rows, with a filter.
- Data Dictionary: 16 column rows, including `return_flag` and `run_id`. The clean CSVs do not carry `run_id`. The database table does.

The charts read `run_history.json` and `defects.csv`, so they always show the pipeline's own numbers. Defects are grouped the way a client reads them: duplicates,
spelling variants, wrong format, missing or invalid, and returns kept. The grouped totals are 42, 115, 162, 68, and 9, which sum to 396.

`run_history.json` holds the client label, the period ("3 weekly drops"), the service text, the rules version, the 3 run rows with file hashes and cleaned-file hashes,
the 4-row run summary, the 15 DQ score rows with definitions, the 6 attempts, and the totals.

## 9. Data-quality checks

`src/checks.py` is the verification suite. It independently recomputes the pipeline from the raw drops and the planted manifest, and compares the result with the
database, the recalculated workbook, the report PDF, and the JSON. It runs 237 checks with 0 failures on the delivered files. I ran it as delivered, and again in a
clean copy after a full rebuild. Both runs passed 237 of 237.

The groups, and what each one proves:

| Group | Checks | What it proves |
|---|---|---|
| Schema | 17 | All 14 tables exist; `messy_sales` has rows for each run |
| Per-run manifest counts | 81 | Rows in, clean, quarantined, duplicates, and total defects match the manifest; each of the 13 defect classes is re-found exactly as planted; revenue before, after, and duplicate revenue match; the bridge closes; revenue before recomputes from the raw CSV; DQ after is at least 99.9% and above DQ before; rules version is 1.0; status is completed |
| Cleaned files | 36 | Each clean CSV exists, row count matches, hash matches the run log, dates are ISO, every amount equals qty × unit price, no duplicate `sale_id`, no duplicate fuzzy key, revenue matches, rows match `clean_sales`, no `Rs.` or comma amounts, no `pcs` quantities, phones all `03XX-XXXXXXX` |
| DQ scores | 24 | All 5 dimension rows exist per run; overall before and after match the run log; overall after equals the mean of the four dimensions |
| Run-log completeness | 12 | Exactly 3 completed runs, week1 to week3 with no gaps; drop file hashes match; finish times are not before start times; 3 cleaned attempts and at least 3 skipped attempts; attempts match the JSON |
| Idempotency | 6 | Still 3 completed runs after the re-run; `clean_sales` total is 1,848; total clean revenue is unchanged; each cleaned file hash still matches |
| Dictionary coverage | 9 | 153 dictionary rows, matching the manifest; every variant maps to a known canonical value; every planted variant is mapped; clean product, category, and city values are all canonical |
| SQL audit tables | 11 | Exact-duplicate groups and fuzzy groups match the planted counts per run; blank qty matches planted missing; `run_summary` TOTAL matches the run log and holds 4 rows |
| Workbook recalc | 27 | The recalc copy exists; all 7 sheets are present in order; zero error values after recalc; Summary KPIs calculate to the expected values, including MAXIFS best DQ 99.98% and AGGREGATE median DQ 99.98%; Run History TOTAL, Defects by Run TOTAL 396, register 396 rows, quarantine 12 rows, dictionary 153 rows |
| Report and JSON | 9 | Report PDF exists, has 4 pages, and is over 50 KB; the 3 charts exist and are over 10 KB each; JSON totals match the database; 396 defects; 3 runs and 6 attempts |
| Variant-input regression | 5 | In a temp copy, a new week4 drop loads and cleans, the run log holds 4 completed runs, a blank unit price row and an out-of-range date row are quarantined, and the week4 clean file is written with rows |

Two honest notes on the suite. First, it pins the sample. The run names, the 153 dictionary rows, the workbook totals, the 396 defects, the 3 runs and 6 attempts, and
the 4-page report are expected values. On a client's real file, those checks fail by design until the expected values are updated. The variant group is the part that
tests new input shapes. Second, the suite needs the built outputs. On a fresh clone, before the build steps, it stops early. Without the LibreOffice recalc copy, the
workbook group reports a failure and the rest of that group does not run. The reproduce steps in section 10 run the recalc before the checks.

The README states 237 checks. That is correct. The pipeline guide and the package note still say 232. They predate the 5 variant-input checks. I use 237 in this
document, because that is what the suite runs.
## 10. How to run / reproduce

From a fresh clone, five steps rebuild everything. Python 3.12 and LibreOffice are required. LibreOffice is not in `requirements.txt`. It is needed for step 4's recalc,
which the checks read.

```bash
pip install -r requirements.txt
python3 src/generate_data.py
python3 src/load_data.py && python3 src/run_pipeline.py && python3 src/run_pipeline.py
python3 src/build_charts.py && python3 src/build_workbook.py && python3 src/recalc.py && python3 src/build_report.py && python3 src/build_guide.py
python3 src/checks.py
```

1. Install the five pinned packages: openpyxl 3.1.2, reportlab 5.0.1, matplotlib 3.8.4, numpy 1.26.4, PyYAML 6.0.2.
2. Generate the SAMPLE drops, manifest, and dictionary, seed 39. Skip this step for a real client file. It overwrites the drops, the manifest, the dictionary, and the
   dictionary document.
3. Load the drops into SQLite, clean all three runs, then run the pipeline a second time. The second run is the idempotency proof: all three drops log
   `skipped_duplicate` and nothing changes.
4. Build the charts, the workbook, the LibreOffice recalc copy, the report PDF, and the guide PDF.
5. Run the verification suite. Expect 237 checks, 0 failures.

I verified these steps in a clean copy with the database, workbook, PDFs, charts, and recalc copy removed. The regenerated drops, manifest, dictionary, clean CSVs, and
defect files were byte-identical to the delivered files. The report and guide PDFs rebuilt at 4 pages each. The checks passed 237 of 237.

To reuse the pack for a real client: replace `data/raw/drops/` with their weekly files, in the same 14 columns and the same order, named to match
`sales_week*_SAMPLE.csv`. Keep the rules file and the dictionary, grow the dictionary with the client's spellings, then re-run steps 3 to 5. The labels, the
sample-pinned checks, and the limits in section 12 need attention before a real delivery. The pipeline guide's reuse note says re-run steps 2 to 9 of its longer list.
Its step 2 is the generator. Do not run the generator over a client's files. The README's shorter list, steps 3 to 5, is the safe one.

To schedule it: `docs/runbook.md` gives a cron line for Linux and a Task Scheduler setup for Windows, both calling `python3 src/run_pipeline.py` weekly. The runner
holds no clock of its own. Read section 12 before relying on the adding-a-week flow, because the loader and the runner interact in a way the runbook does not state.

## 11. Results

The three runs, as logged in `run_history`:

| Run | Period | Rows in → clean | Duplicates | Quarantined | Defects | Revenue before → after (PKR) | DQ before → after |
|---|---|---|---|---|---|---|---|
| week1 | 2–8 Nov 2026 | 617 → 595 | 17 | 5 | 162 | 6,459,301 → 6,290,403 | 98.11% → 99.97% |
| week2 | 9–15 Nov 2026 | 634 → 616 | 14 | 4 | 129 | 6,261,692 → 6,148,779 | 98.52% → 99.98% |
| week3 | 16–22 Nov 2026 | 651 → 637 | 11 | 3 | 105 | 6,924,763 → 6,757,055 | 98.85% → 99.98% |
| Total | 2–22 Nov 2026 | 1,902 → 1,848 | 42 | 12 | 396 | 19,645,756 → 19,196,237 | 98.49% → 99.98% average |

Duplicate revenue removed per run: PKR 168,898, then PKR 112,913, then PKR 167,708. As a share of revenue received, that is 2.61%, 1.80%, and 2.42%, and 2.29% overall.
The DQ gain per run is 1.86, 1.46, and 1.13 percentage points. The TOTAL row of `run_summary` shows a DQ gain of 1.48 points. That is the difference of the unrounded
averages. The rounded averages, 99.98 minus 98.49, differ by 1.49. Both come from the same scores.

Defects by class, all three runs. The grouped view is what the report and charts show. The detailed counts are what the register holds:

| Group | Classes | week1 | week2 | week3 | Total |
|---|---|---|---|---|---|
| Duplicates | exact 30, fuzzy 12 | 17 | 14 | 11 | 42 |
| Spelling variants | product 48, category 37, city 30 | 47 | 38 | 30 | 115 |
| Wrong format | date 37, amount 44, qty 37, phone 44 | 66 | 52 | 44 | 162 |
| Missing / invalid | email 19, whitespace 37, missing 12 | 28 | 22 | 18 | 68 |
| Returns kept | negative qty 9 | 4 | 3 | 2 | 9 |
| Total | 13 classes | 162 | 129 | 105 | 396 |

Data quality by dimension, before → after, per run:

| Dimension | week1 | week2 | week3 | Average |
|---|---|---|---|---|
| Completeness | 99.83% → 99.90% | 99.85% → 99.93% | 99.88% → 99.94% | 99.85% → 99.92% |
| Validity | 98.08% → 100% | 98.57% → 100% | 98.86% → 100% | 98.50% → 100% |
| Consistency | 97.29% → 100% | 97.87% → 100% | 98.35% → 100% | 97.84% → 100% |
| Uniqueness | 97.24% → 100% | 97.79% → 100% | 98.31% → 100% | 97.78% → 100% |
| Overall | 98.11% → 99.97% | 98.52% → 99.98% | 98.85% → 99.98% | 98.49% → 99.98% |

Completeness after cleaning stays below 100% for one reason only: blank emails. Week 1 ends with 8 blank emails, week 2 with 6, and week 3 with 5. That is 19 in total:
15 that arrived blank and 4 that arrived malformed and were blanked. The README's line "15 blank emails stay blank" counts only the ones that arrived blank.

Returns per run: week 1 keeps 4 returns worth PKR -41,774, week 2 keeps 3 worth PKR -45,204, and week 3 keeps 2 worth PKR -3,090. The total is 9 returns, PKR -90,068,
kept in the clean revenue.

The clean files together hold 1,848 lines, 1,116 orders, 376 customers, and 2,871 units. By category, Electronics holds 366 lines and PKR 11,040,978, Home & Kitchen 363
lines and PKR 4,214,278, Clothing 382 lines and PKR 1,636,945, Groceries 438 lines and PKR 1,274,955, and Beauty & Care 299 lines and PKR 1,029,081. By channel, Store
holds 965 lines and PKR 9,512,837, Online 583 lines and PKR 6,679,810, and WhatsApp 300 lines and PKR 3,003,590. These splits describe the sample. They are not findings
about a real shop.

The idempotency result: 3 completed runs and 6 attempts in the log. Three attempts cleaned. Three attempts were skipped as duplicates. The clean files' SHA-256 hashes
match the hashes recorded at clean time. Total clean revenue stayed PKR 19,196,237 after the re-run.

## 12. Limitations & honest notes

What this pack does not do, stated plainly:

- This is SAMPLE data. Margalla Traders is fictional. The period is three November 2026 weeks. The defect mix is the set this sample was built to show, and the
  improving trend is planted: defect counts fall 162, 129, 105 because I set them that way. A real file has its own tables and its own defect mix. No result here is a
  finding about a real business.
- There is no scheduler in the repo. The runner holds no daemon and no clock. The cron line and Task Scheduler setup in the runbook are instructions, not a running job.
  I simulated the scheduled runs by running the runner twice.
- Adding a week needs the loader, not just the runner. The runbook says: drop the file and run the pipeline. I tested that. A new week4 file, run through the pipeline
  alone, cleans 0 rows, writes an empty clean file, and logs a completed run with DQ 100%. The runner reads staging tables that only the loader fills. Worse, the file's
  hash is then recorded as completed, so a later correct load would skip it. The working flow is load, then run. But the loader deletes the database first, so the run
  log, the attempts, and the idempotency proof are rebuilt from scratch each time. The log is persistent only between loads. This is the pack's biggest limit.
- A corrected file cannot simply be re-run. If a quarantined row is fixed and the same week's file changes, its hash changes, so the runner tries to clean it again into
  tables that already hold that run. I tested this. It stops with a uniqueness error on the quarantine table. The runbook's advice to fix the file and re-run the
  pipeline does not work as written. The recovery today is a full reload and re-run of every drop.
- Growing the dictionary has the same shape. Canonical forms are computed at load time. Adding a spelling and re-running only the pipeline does not heal the row. It
  quarantines again. A reload is required, with the run-log cost above.
- Parts of the rules file are documentation, not code. The runner reads the rules version, watch folder, and file pattern. The cleaner reads the validation ranges and
  the DQ definition text. The dedupe keys and enabled flags, the standardisation fields and dictionary path, the parsing forms, the quarantine toggles, the
  `must_equal_qty_x_price` flag, and the idempotency settings are not read by any script. Changing them changes nothing. The loader also hardcodes the drops folder and
  the dictionary path, so it ignores the watch folder setting. The rules file describes the setup honestly, but only part of it drives the code.
- File names must match `sales_week*_SAMPLE.csv`. A client file named `sales_week4.csv`, as the runbook's weekly table suggests, does not match. The runner ignores it.
  The rules file comment says non-matching files are reported in the run log. In the code, they are not reported anywhere. They are silently skipped.
- The runner does not rebuild the report, workbook, or charts. It writes clean CSVs, defect files, and `run_history.json`. The report, workbook, and charts need the
  build steps after it. The runbook and report wording imply the runner rebuilds them. It does not.
- Fuzzy dedupe can remove a genuine repeat. The key is order, canonical product, qty, unit price, amount, and customer. It does not include date or channel. Two real
  lines for the same product at the same price on one order would lose the second line. The sample generator picks distinct products per order, so the sample never
  tests this. Exact dedupe has the same shape: two truly identical lines lose one copy.
- Dedupe works inside one week only. The same sale sent in two different weeks is kept twice. There is no cross-week check.
- The money bridge closes because quarantined rows have blank amounts. Revenue before counts every parseable amount in the drop, duplicates included. If a row
  quarantined for a missing qty but carried an amount, that amount would sit in revenue before, leave with the quarantine, and not appear in duplicate revenue. The
  bridge would not close without a quarantine term.
- Some fields are not validated. A phone that fits none of the four forms keeps its raw form in the clean file. Blank channel, customer, order, name, or phone values
  are not quarantined. Only a blank or repeated `sale_id` is. A product paired with the wrong category is not checked, because each field is standardised on its own. A
  unit price typed as text is parsed, but no defect is logged for it, unlike amount and qty.
- The dictionary matches exactly. A spelling not listed, even a new casing of a known product, quarantines its row. That is the safe choice, and it means the dictionary
  must grow with the client's spellings. It never merges two different products.
- DQ scores compare slightly different things before and after. Before scores count duplicate rows in their denominators. After completeness counts only blank emails,
  over 14 fields per row, though the clean file has 15 columns. After consistency checks 3 fields, before checks 4. After uniqueness checks `sale_id` only. A parseable
  non-ISO date passes validity before cleaning. The scores are useful and defined, but they are not a like-for-like measurement of the same cells.
- A quarantine for a reason other than missing values is logged as defect type `quarantined_other`. That class is not one of the 13 sample classes. The workbook's
  Defects by Run sheet would show it, because it builds rows from the data. The report groups and the chart groups do not include it, so their totals would fall short
  of the register on such a file. Its field is always recorded as `qty / line_amount_pkr`, whatever the real reason was.
- The checks pin the sample, as section 9 states. They also need LibreOffice for the recalc copy and the built outputs in place. The variant group copies the whole
  project tree into a temp folder and runs the loader and runner there. It proves a fourth week and two bad-row shapes. It does not test the adding-a-week flow against
  an existing run log, which is where the limit above sits.
- Labels are hardcoded in places. The report, workbook, charts, guide, and JSON name Margalla Traders, SAMPLE, and the November 2026 period. The report's quarantine
  table lists every quarantined row, which suits 12 rows and would not suit hundreds. Numbers follow the data. Labels do not.
- The generator overwrites. Run over a client's drops, it replaces them with sample data, and also replaces the manifest, the dictionary, and the dictionary document.
  The pipeline guide's reuse steps point at the generator. The README's reuse steps do not. Follow the README.
- Two documents carry a stale check count. The pipeline guide and the package note say 232 checks. The suite runs 237. The README says 237, which is correct.
- The workbook's MINIFS row is mislabelled "Worst revenue removed %". MIN returns the smallest percent, the cleanest run by duplicate money. The note beside it says so.
  The title does not.
- There are no foreign keys and no indexes. The audit tables are keyless `CREATE TABLE ... AS SELECT` results. For three weekly drops this is fine. It is not a design I
  would scale unchanged.
- Run timestamps are local time with no timezone, at one-second precision. In the sample, each run starts and finishes inside the same second or the next.
- The pack never invents a sale, an amount, a quantity, or an email. A missing value is reported as missing. That is a deliberate limit, and it is the point of the
  quarantine design.

## 13. File structure

Every file in the repo, one line each. The database and the recalc copy are built locally and are not committed.

```
.
├── .gitignore                  Excludes the database, caches, and recalc copy
├── LICENSE                     Copyright, all rights reserved
├── PACKAGE-NOTE.md             Service tiers and delivery promise
├── README.md                   Project summary, numbers, and run steps
├── DOCUMENTATION.md            This document
├── requirements.txt            Five pinned Python packages
├── config/
│   └── cleaning_rules.yaml     Rules version 1.0: watch folder, dedupe, forms, validation, quarantine, DQ, idempotency
├── data/
│   ├── README.md               Data dictionary for the drops
│   ├── schema.sql              Schema for the 9 core tables; audit tables noted
│   ├── standardisation_dictionary.csv  153-row dictionary, shared by all runs
│   ├── raw/
│   │   ├── data_manifest.json  Planted-defect list and counts per week
│   │   └── drops/
│   │       ├── sales_week1_SAMPLE.csv  Week 1 drop, 617 rows
│   │       ├── sales_week2_SAMPLE.csv  Week 2 drop, 634 rows
│   │       └── sales_week3_SAMPLE.csv  Week 3 drop, 651 rows
│   └── processed/
│       └── margalla.db         Built database, local only
├── docs/
│   ├── pipeline_guide.md       How the pipeline works, run table, reproduce steps
│   ├── pipeline_guide.pdf      The guide as a 4-page PDF
│   ├── runbook.md              Weekly rhythm, scheduling, intake checklist, failures
│   └── standardisation_dictionary.md  The dictionary as a readable document
├── outputs/
│   ├── cleaned_week1_SAMPLE.csv  Week 1 clean file, 595 lines
│   ├── cleaned_week2_SAMPLE.csv  Week 2 clean file, 616 lines
│   ├── cleaned_week3_SAMPLE.csv  Week 3 clean file, 637 lines
│   ├── before_after_report_SAMPLE.pdf  4-page before/after report
│   ├── run_log_workbook_SAMPLE.xlsx    7-sheet run-log workbook
│   ├── run_history.json        Machine-readable run log
│   ├── defects.csv             396 defect rows, all runs
│   ├── cleaning_decisions.csv  396 decisions with per-run numbers
│   ├── defects_by_type.png     Chart: defects by grouped class per run
│   ├── dq_trend.png            Chart: DQ before vs after per run
│   ├── revenue_before_after.png  Chart: revenue before vs after per run
│   └── .recalc/
│       └── run_log_workbook_SAMPLE.xlsx  LibreOffice recalc copy, local only
├── sql/
│   ├── 01_duplicate_candidates.sql   Exact and fuzzy duplicate groups
│   ├── 02_standardisation_audit.sql  Non-canonical counts per field and run
│   ├── 03_completeness.sql           Blank counts per column and run
│   └── 04_run_summary.sql            Per-run summary plus TOTAL row
└── src/
    ├── generate_data.py        Generates the SAMPLE drops, manifest, dictionary (seed 39)
    ├── load_data.py            Schema, staging, parsed tables, SQL audits 01–03
    ├── clean.py                Per-run cleaner: dedupe, quarantine, standardise, score
    ├── run_pipeline.py         The runner the scheduler calls; run log and JSON
    ├── build_charts.py         The three charts
    ├── build_workbook.py       The run-log workbook
    ├── recalc.py               LibreOffice headless recalc of the workbook
    ├── build_report.py         The before/after report PDF
    ├── build_guide.py          Renders the pipeline guide PDF
    └── checks.py               Verification suite, 237 checks
```
