# Runbook — the weekly cleansing service, week after week

**P39 Data Cleansing Automation Pack — Margalla Traders (SAMPLE)**

This is the operations page: what happens every week, who does
what, and what to do when something goes wrong. The pipeline
guide (`docs/pipeline_guide.md`) explains how it works; this page
explains how it runs.

## The weekly rhythm

| Day | Who | What |
|---|---|---|
| Monday morning | Client | Drops the week's sales file in the watch folder (`data/raw/drops/`), same 14 columns, named `sales_weekN.csv` |
| Monday 09:00 | Scheduler | Runs `python3 src/run_pipeline.py` (see below) |
| Monday 09:05 | Pipeline | Cleans the new drop, writes the clean CSV, appends the run to the run log, rebuilds the report, workbook and charts |
| Monday | Analyst | Checks the run log (one line per run), sends the client the clean file + the before/after report |

## Scheduling it (two lines)

**Linux / cron** — every Monday at 09:00:

```
0 9 * * 1 cd /path/to/p39-data-cleansing-automation-pack && python3 src/run_pipeline.py >> logs/pipeline.log 2>&1
```

**Windows / Task Scheduler** — a weekly trigger, Monday 09:00,
action: `python.exe src\run_pipeline.py`, "Start in" set to the
repo folder. That is the whole setup — the runner holds no daemon
and no clock of its own, by design.

## The intake checklist (before the clock starts)

Run through this on every new drop, before the pipeline runs:

1. The file has the same 14 columns, in the same order.
2. The file name matches `sales_week*_SAMPLE.csv` (the pattern in
   `config/cleaning_rules.yaml`) — anything else is ignored, never
   silently cleaned.
3. The file is the week's sales only — one row per sale line.
4. If the client changed a column, update the rules file first
   and bump `rules_version` — never edit a drop in place.

## When something goes wrong

| Symptom | What it means | What to do |
|---|---|---|
| A run is logged `skipped_duplicate` | The same file was already cleaned (the job fired twice, or the file was dropped twice) | Nothing — that is the idempotency proof working. Check the run log to confirm which run it was. |
| Rows quarantined | Missing qty/amount, an unparseable date, an amount that is not qty × price, or a value the dictionary does not know | Read the reason in the Quarantine sheet, ask the client for the missing value or the correct spelling, add a new spelling to the dictionary once, re-run the pipeline on the corrected file. |
| DQ after is below 99.9% | A new defect class arrived that the rules do not cover | Read the Defect Register, add the rule to `config/cleaning_rules.yaml`, bump `rules_version`, re-run. |
| The pipeline exits with an error | A drop does not match the intake checklist | Fix the file (never edit the scripts to fit a bad file), re-run. The database is untouched until a run completes — a failed run leaves no half-written log. |
| A file is ignored entirely | Its name does not match the watch pattern | Rename it to the pattern and re-run. |

## Adding a week

Drop the file in the watch folder and run the pipeline. That is
all. The rules, the dictionary and the run log carry over
unchanged; the new run appends one row to `run_history` and the
report, workbook and charts rebuild with four runs instead of
three.

## Growing the dictionary

A new spelling arrives (a product typed a new way, a new city):
the row quarantines with reason "unknown product/category/city".
Add one line to `data/standardisation_dictionary.csv` — the messy
spelling and its canonical value — and re-run the pipeline. The
row cleans on the next run, and the spelling is handled forever
after. Never add a spelling you are not sure about: two different
products must never be merged.

## What the client receives every week

- `outputs/cleaned_<run>_SAMPLE.csv` — the clean file, canonical
  spellings, ISO dates, plain numbers.
- `outputs/before_after_report_SAMPLE.pdf` — the before/after
  report, rebuilt with every run.
- `outputs/run_log_workbook_SAMPLE.xlsx` — the run log with live
  formulas, the defect register and the quarantine list.
- `outputs/run_history.json` — the machine-readable run log.
