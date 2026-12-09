# PACKAGE NOTE — P39 Data Cleansing Automation Pack

**Fiverr-ready gig note. SAMPLE delivery on synthetic data — the
packaging, the tiers and the delivery promise are real; the client
history is not faked.**

## Gig title

**I will set up your weekly data cleansing pipeline — messy file in,
clean file back, every week**

## What the client pays for

> "Send us the messy file every week, get a clean one back every week."

A shop that types its sales into a spreadsheet does not want a
one-off clean — it wants the file back clean every week, with every
change named, and the same rules applied next week without
re-explaining anything. This pack is the setup + the pipeline that
does it: one rules file and one dictionary, done once, then a
scheduled run every week — watch folder → clean → before/after
report + run log.

## What's included (every tier)

- The cleaning rules file (`config/cleaning_rules.yaml`) — dedupe,
  accepted forms, validation ranges, quarantine rules — set up once
- The standardisation dictionary (product / category / city) —
  grows with the client's spellings, never guesses
- The runner (`src/run_pipeline.py`) — the scheduler calls it once
  a week; re-runs are skipped by file hash, never double-counted
- The run log (`run_history` + workbook) — every run, every
  decision, every rupee, in one place
- The before/after report PDF + the clean CSV, every week
- The verification suite — every number recomputed from the raw
  files, never typed

## Tiers

### Basic — $20 · 2 days
- **One weekly drop cleaned** (up to 1,000 rows): the clean CSV +
  the before/after report for that week
- The rules file + dictionary set up for the client's columns
- Defect register (every defect named by sale) + quarantine list
- 1 revision

### Standard — $65 · 4 days · **most popular**
- **Everything in Basic, for 4 weekly drops** (up to 1,000 rows
  each): 4 clean CSVs + the run log covering all 4 weeks
- The pipeline guide + the weekly runbook (scheduling, intake
  checklist, what to do when something goes wrong)
- The run-log workbook with live formulas (Summary KPIs, Defects
  by Run, Defect Register, Quarantine, Dictionary)
- The 3 charts (defects by type, DQ trend, revenue before/after)
- 2 revisions

### Premium — $140 · 7 days
- **Everything in Standard, for 12 weekly drops** (a full
  quarter, up to 1,000 rows each) + the scheduler set up on the
  client's machine (cron / Task Scheduler, two lines)
- A quarter-end summary: the DQ trend across all 12 weeks, the
  money bridge for the quarter, the dictionary grown by the
  quarter's new spellings
- A 30-minute walkthrough call (or recorded video) on running the
  pipeline and growing the dictionary
- Priority support for the first month — a quarantined row is
  answered within a day
- 3 revisions

## Delivery promise

- Basic: clean file + report in 2 days from the drop
- Standard: 4 weekly drops cleaned on the agreed weekday, every week
- Premium: 12 weekly drops + scheduler live by day 7, then every week
- Every delivery: the clean file, the before/after report, the run
  log — and every number recomputed, never typed

## What the client sends

One file per week, same 14 columns (sale id, date, order, customer,
phone, email, channel, product, category, city, qty, unit price,
amount). Same columns every week — the pipeline does the rest.

## Honesty note (in the gig, in plain words)

The sample in this repo is synthetic demo data for a fictional
store — the pipeline, the rules, the dictionary and the run log
are the real delivery, proven on that demo. A real order runs the
same pipeline on the client's own file.

## The SAMPLE proof (Margalla Traders, 3 weekly drops, Nov 2026)

- 1,902 rows in → 1,848 clean · 42 duplicates removed · 12 quarantined
- Revenue PKR 19,645,756 → PKR 19,196,237 — PKR 449,519 (2.29%) was the same sales counted twice
- Data-quality score 98.49% → 99.98% on average; the files get cleaner every week (defects 162 → 129 → 105)
- Idempotency proven: re-running all 3 drops changed nothing — 3 runs skipped as duplicates, clean files byte-identical
- 232 verification checks, 0 failures
