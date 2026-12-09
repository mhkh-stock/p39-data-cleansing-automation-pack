# Data — P39 Data Cleansing Automation Pack (Margalla Traders, SAMPLE)

**All data in this repo is synthetic SAMPLE data** — a fictional
general store in Islamabad, generated with a fixed seed (39).
Nothing here is a real shop's books.

## The watch folder — where the weekly drops land

| File | What it is |
|---|---|
| `raw/drops/sales_week1_SAMPLE.csv` (617 rows) | Week 1 drop, 2–8 Nov 2026 — 600 sale lines + 17 duplicates |
| `raw/drops/sales_week2_SAMPLE.csv` (634 rows) | Week 2 drop, 9–15 Nov 2026 — 620 sale lines + 14 duplicates |
| `raw/drops/sales_week3_SAMPLE.csv` (651 rows) | Week 3 drop, 16–22 Nov 2026 — 640 sale lines + 11 duplicates |
| `raw/data_manifest.json` | Counts + the planted-defect list per week — the contract the checks verify against |

The runner (`src/run_pipeline.py`) scans `raw/drops/` for
`sales_week*_SAMPLE.csv` in order. A real client drops the new
week's file in the same folder, in the same columns — nothing
else changes.

## The shared setup — done once, used by every run

| File | What it is |
|---|---|
| `standardisation_dictionary.csv` (153 rows) | Every messy spelling → canonical value (product / category / city) |
| `../config/cleaning_rules.yaml` | The rules: dedupe keys, accepted forms, validation ranges, quarantine rules, DQ definitions, idempotency |

## Columns (all 14, in every drop)

| Column | Type (as received) | Meaning |
|---|---|---|
| sale_id | text | Sale-line ID (`WEEK1-0001` …; `WEEK1-D001` = a fuzzy-duplicate copy) |
| sale_date | text | Date — ISO, `DD/MM/YYYY` or `12 Jan 2026` in the raw file; always ISO after cleaning |
| order_id | text | Order the line belongs to (`ORD-WEEK1-0001` …) |
| customer_id | text | Customer (`CUST-001` … `CUST-400`) |
| customer_name | text | Customer name (sometimes with leading/trailing spaces in the raw file) |
| phone | text | Phone in one of four forms in the raw file; `03XX-XXXXXXX` after cleaning |
| email | text | Email — blank or malformed in the raw file for the planted defects |
| channel | text | Store / Online / WhatsApp |
| product | text | Product name (sometimes a non-canonical spelling) |
| category | text | Category (sometimes a non-canonical spelling) |
| city | text | City (sometimes a non-canonical spelling) |
| qty | text | Quantity — plain, `2 pcs`, or blank; negative = a return |
| unit_price_pkr | text | Price per unit, PKR |
| line_amount_pkr | text | Line amount — plain, `1,500` or `Rs. 1,500`; blank on quarantined rows |

## The database (built, never committed)

`processed/margalla.db` is built by `src/load_data.py` +
`src/run_pipeline.py` from the scripts above. Tables: `staging_messy`
(the drops verbatim) · `messy_sales` (parsed, raw + canonical side
by side) · `std_dictionary` · `clean_sales` · `quarantine` ·
`cleaning_decisions` · `dq_scores` (per run) · `run_history` (the
persistent run log) · `run_attempts` (every invocation, including
skipped re-runs) · the four SQL audit tables. Schema:
`data/schema.sql`.
