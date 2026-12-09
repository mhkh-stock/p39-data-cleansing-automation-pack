# P39 — Data Cleansing Automation Pack: send us the messy file every week, get a clean one back every week

**Client (SAMPLE):** Margalla Traders, Islamabad — general store
that sends its sales file every week · **Period:** 2–22 Nov 2026
(3 weekly drops) · **Status: SAMPLE delivery on synthetic data**
**Tools:** Python (pipeline + rules) · SQL (SQLite run log) · Excel
(live formulas, MAXIFS/MINIFS/AGGREGATE)
**Deliverable:** `outputs/before_after_report_SAMPLE.pdf` (4 pages) +
`outputs/run_log_workbook_SAMPLE.xlsx` +
`outputs/cleaned_week1_SAMPLE.csv` +
`outputs/cleaned_week2_SAMPLE.csv` +
`outputs/cleaned_week3_SAMPLE.csv` + `outputs/run_history.json` —
three clean files, a before/after report that proves what changed,
and a run log that keeps every week's proof in one place

> ⚠️ **What this is and is not.** Margalla Traders, the customers,
> the products and the 1,860 sale lines are synthetic SAMPLE data,
> generated in this repo with a fixed seed — not a real shop's
> books. What is real is the pipeline: the same rules file, the
> same dictionary, the same run log and the same before/after
> report run unchanged on the client's real weekly file, and every
> number in the pack is recomputed from the loaded data, never
> typed. The 396 defects in the sample were planted on purpose so
> the pipeline could be proven against them — it re-found exactly
> those 396, no more, no fewer.

## P35 vs P39 — the service, automated

P35 proved the one-off cleansing **service**: intake spec, dedupe
rules, standardisation dictionary, before/after report on one
file — send a messy file, get a clean one back. P39 is the
**automated follow-on**: a scheduled pipeline — watch folder →
clean → before/after report + run log — where the setup (the
rules file and the dictionary) is done ONCE and every weekly drop
runs through it unchanged. P2 cleaned a file once; P13 audited
one; P35 is the service; P39 is the pipeline that runs the
service every week without re-doing the setup.

## Business question it answers

> "Send us the messy file every week, get a clean one back every week."

A shop that types its sales into a spreadsheet every day does not
want a lecture on data quality — it wants the file back clean
every week, with every change named, and with the same rules
applied next week without re-explaining anything. This delivery
answers it with three clean files (1,848 lines), a before/after
report that names all 396 defects by `sale_id`, a run log that
holds all three runs in one place, a data-quality score that rose
from 98.49% to 99.98% on average, and a money bridge that closes
to the rupee: **PKR 19,645,756 in, PKR 19,196,237 out —
PKR 449,519 (2.29%) was the same sales counted twice.**

## The method (plainly stated)

**Setup, once:** `config/cleaning_rules.yaml` (dedupe keys,
accepted forms, validation ranges, quarantine rules, DQ
definitions, idempotency) + `data/standardisation_dictionary.csv`
(153 rows: every messy spelling → canonical value). A new week =
a new file in the watch folder, nothing else.

**Run, every week:** `src/run_pipeline.py` — the scheduler's job
(a cron line or a Task Scheduler task, `docs/runbook.md`) — scans
the watch folder, checks the run log first (same file's SHA-256
already completed? → logged `skipped_duplicate`, nothing touched),
cleans the new drop, writes the clean CSV and appends the run to
`run_history`, the persistent run log.

**Clean, in order:** exact dedupe → fuzzy dedupe → quarantine →
standardise → score. Anything the pipeline cannot fix is
quarantined and listed with its reason, never invented: a row
missing a quantity or an amount is held back, and a missing email
stays blank. Negative qty is kept as a return (`return_flag = 1`),
never deleted.

**Prove:** four SQL audit queries the client keeps
(`01_duplicate_candidates.sql`, `02_standardisation_audit.sql`,
`03_completeness.sql`, `04_run_summary.sql`), a 396-row defect
register naming every defect by `sale_id` and run, an idempotency
proof (re-running all three drops changed nothing — 3
`skipped_duplicate` attempts, byte-identical clean files), and a
verification suite (`src/checks.py`, 232 checks, 0 failures) that
independently recomputes the whole pipeline from the raw drops
and compares it with the database, the workbook (recalculated in
LibreOffice), the report PDF and the summary JSON.

**Limits, stated upfront:** this is SAMPLE data — a fictional
store, three November 2026 weeks only, and the defect mix here is
the set this sample was built to show. A real file has its own
tables and its own defect mix; the scripts take the client's file
as input and the dictionary grows with it. The runner holds no
daemon and no clock of its own — the schedule is the client's
cron / Task Scheduler job, two lines in the runbook. The pack
never invents a sale, an amount, a quantity or an email — a
missing value is reported as missing, not filled in.

## What is inside

| File | What it does |
|---|---|
| `outputs/before_after_report_SAMPLE.pdf` | The deliverable: 4-page before/after report — the result, the run table, the money bridge, defects by class, DQ by dimension, quarantine + returns, the idempotency proof, how the service runs |
| `outputs/run_log_workbook_SAMPLE.xlsx` | The deliverable: Summary (live KPIs, MAXIFS/MINIFS/AGGREGATE) + Run History + Defects by Run + Defect Register (396 rows) + Quarantine (12 rows) + Dictionary (153 rows) + Data Dictionary |
| `outputs/cleaned_week1_SAMPLE.csv` (595 lines) | The deliverable: week 1's clean file — canonical spellings, ISO dates, plain numbers |
| `outputs/cleaned_week2_SAMPLE.csv` (616 lines) | The deliverable: week 2's clean file |
| `outputs/cleaned_week3_SAMPLE.csv` (637 lines) | The deliverable: week 3's clean file |
| `outputs/run_history.json` | Machine-readable run log: 3 completed runs, 6 attempts, totals |
| `outputs/defects.csv` / `outputs/cleaning_decisions.csv` | One row per defect, all runs, named by `sale_id` |
| `config/cleaning_rules.yaml` | The rules: the setup done once — dedupe, forms, validation, quarantine, DQ, idempotency |
| `data/standardisation_dictionary.csv` | The reusable dictionary: 153 rows, every messy spelling → canonical value |
| `data/raw/drops/sales_week*_SAMPLE.csv` | The three weekly drops as received (617 / 634 / 651 rows) |
| `data/raw/data_manifest.json` | Counts + the planted-defect list per week the checks verify against |
| `docs/pipeline_guide.md` (+ PDF) | How the pipeline works, the run table, the reproduce steps |
| `docs/runbook.md` | The weekly service: scheduling, intake checklist, what to do when something goes wrong |
| `docs/standardisation_dictionary.md` | The dictionary as a readable document |
| `data/processed/margalla.db` | The built database — run log + all decisions (NOT committed; rebuilds from the scripts) |
| `data/schema.sql` | The schema — staging, parsed, clean, quarantine, decisions, DQ, run_history, run_attempts |
| `data/README.md` | Data dictionary |
| `src/run_pipeline.py` | The runner: watch folder → clean → run log (the scheduler calls this) |
| `src/clean.py` | The per-run cleaner, rules read from the config file |
| `src/generate_data.py` | Generates the SAMPLE drops (seed 39, deterministic) |
| `src/load_data.py` | Schema + staging + parsed tables + audit tables |
| `src/build_charts.py` / `src/build_workbook.py` / `src/build_report.py` / `src/build_guide.py` | Charts, workbook, report PDF, guide PDF |
| `src/recalc.py` | Recalculates the workbook in LibreOffice (headless) |
| `src/checks.py` | Verification suite — 232 checks, all passing |

## The numbers (computed, not typed)

- **1,902 rows in → 1,848 clean · 42 duplicates removed (30 exact + 12 fuzzy) · 12 quarantined**
- **Revenue PKR 19,645,756 → PKR 19,196,237 — PKR 449,519 (2.29%) removed with the duplicates; the bridge closes to the rupee**
- **Data-quality score 98.49% → 99.98% on average** — completeness 99.85% → 99.92%, validity 98.50% → 100%, consistency 97.84% → 100%, uniqueness 97.78% → 100%
- **The files get cleaner every week: defects 162 → 129 → 105; as-received DQ 98.11% → 98.52% → 98.85%**
- **9 returns kept, PKR −90,068** — deleting them would have overstated revenue by that much
- **15 blank emails stay blank** — the pack never invents a customer's email
- **25 products, 5 categories, 5 cities, 3 channels** in the clean files
- **Idempotency: 3 re-runs skipped as duplicates, clean files byte-identical, revenue unchanged**

## The three runs

| Run | Drop | Rows in → clean | Duplicates | Quarantined | Defects | Revenue before → after | DQ before → after |
|---|---|---|---|---|---|---|---|
| week1 | 2–8 Nov 2026 | 617 → 595 | 17 | 5 | 162 | PKR 6,459,301 → 6,290,403 | 98.11% → 99.97% |
| week2 | 9–15 Nov 2026 | 634 → 616 | 14 | 4 | 129 | PKR 6,261,692 → 6,148,779 | 98.52% → 99.98% |
| week3 | 16–22 Nov 2026 | 651 → 637 | 11 | 3 | 105 | PKR 6,924,763 → 6,757,055 | 98.85% → 99.98% |
| **Total** | | **1,902 → 1,848** | **42** | **12** | **396** | **PKR 19,645,756 → 19,196,237** | **98.49% → 99.98%** |

## Defects by class (all three runs)

| Defect class | week1 | week2 | week3 | Total |
|---|---|---|---|---|
| Duplicates (exact + fuzzy) | 17 | 14 | 11 | 42 |
| Spelling variants (product / category / city) | 47 | 38 | 30 | 115 |
| Wrong format (date / amount / qty / phone) | 66 | 52 | 44 | 162 |
| Missing / invalid (email / whitespace / missing) | 28 | 22 | 18 | 68 |
| Returns kept (negative qty) | 4 | 3 | 2 | 9 |
| **Total** | **162** | **129** | **105** | **396** |

## How to run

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
python3 src/checks.py          # verification suite — 232 checks, 0 failures
```

To reuse it for a real client: replace `data/raw/drops/` with
their weekly files (same 14 columns), keep the rules file and the
dictionary, then re-run steps 2–9. The pipeline, the workbook and
the PDF rebuild themselves from the new drops. To add week 4:
drop the file in the watch folder and run the pipeline — the
rules, the dictionary and the run log carry over unchanged.
