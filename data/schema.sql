-- P39 — Data Cleansing Automation Pack: schema (Margalla Traders,
-- Islamabad). The pipeline tables are P35's, extended with a run:
-- every row carries run_id ("week1" / "week2" / "week3") so three
-- weekly drops live in ONE database and the run log is a query, not
-- a folder of files. run_history is the persistent run log the
-- client keeps; run_attempts records every invocation, including
-- re-runs that were skipped as duplicates (idempotency proof).
-- staging_messy holds each drop verbatim (all text, as received).
-- messy_sales is the parsed view: raw + canonical side by side.
-- clean_sales / quarantine / cleaning_decisions are built per run
-- by src/clean.py, which applies config/cleaning_rules.yaml and the
-- standardisation dictionary. The sql/ audit tables are built by
-- the sql/ files (01–03 from src/load_data.py, 04 from
-- src/run_pipeline.py after all runs complete).
-- The .db rebuilds from the scripts and is never committed.
-- Run: sqlite3 data/processed/margalla.db < data/schema.sql
-- (or via src/load_data.py, which runs the schema + sql/01–03).

DROP TABLE IF EXISTS staging_messy;
DROP TABLE IF EXISTS messy_sales;
DROP TABLE IF EXISTS std_dictionary;
DROP TABLE IF EXISTS clean_sales;
DROP TABLE IF EXISTS quarantine;
DROP TABLE IF EXISTS cleaning_decisions;
DROP TABLE IF EXISTS dq_scores;
DROP TABLE IF EXISTS run_history;
DROP TABLE IF EXISTS run_attempts;
DROP TABLE IF EXISTS duplicate_candidates_exact;
DROP TABLE IF EXISTS duplicate_candidates_fuzzy;
DROP TABLE IF EXISTS standardisation_audit;
DROP TABLE IF EXISTS completeness;
DROP TABLE IF EXISTS run_summary;

-- ---------- the persistent run log (the client keeps this) ----------
CREATE TABLE run_history (
    run_id              TEXT PRIMARY KEY,  -- week1 / week2 / week3
    drop_file           TEXT NOT NULL,     -- file name in the watch folder
    file_sha256         TEXT NOT NULL,     -- idempotency key
    rules_version       TEXT NOT NULL,     -- cleaning_rules.yaml version
    status              TEXT NOT NULL,     -- completed
    rows_in             INTEGER NOT NULL,
    rows_clean          INTEGER NOT NULL,
    duplicates_removed  INTEGER NOT NULL,
    rows_quarantined    INTEGER NOT NULL,
    total_defects       INTEGER NOT NULL,
    revenue_before_pkr  REAL NOT NULL,
    revenue_after_pkr   REAL NOT NULL,
    duplicate_revenue_pkr REAL NOT NULL,
    dq_before_pct       REAL NOT NULL,
    dq_after_pct        REAL NOT NULL,
    cleaned_file_sha256 TEXT NOT NULL,     -- cleaned CSV hash (re-run proof)
    started_at          TEXT NOT NULL,
    finished_at         TEXT NOT NULL
);

-- ---------- every invocation, including skipped re-runs ----------
CREATE TABLE run_attempts (
    attempt_id          INTEGER PRIMARY KEY,
    run_id              TEXT NOT NULL,
    drop_file           TEXT NOT NULL,
    file_sha256         TEXT NOT NULL,
    outcome             TEXT NOT NULL,     -- cleaned / skipped_duplicate
    note                TEXT NOT NULL,
    attempted_at        TEXT NOT NULL
);

-- ---------- staging: the messy drops, verbatim ----------
CREATE TABLE staging_messy (
    row_no          INTEGER,              -- 1-based line in its drop file
    run_id          TEXT NOT NULL,         -- week1 / week2 / week3
    sale_id         TEXT,
    sale_date       TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    customer_name   TEXT,
    phone           TEXT,
    email           TEXT,
    channel         TEXT,
    product         TEXT,
    category        TEXT,
    city            TEXT,
    qty             TEXT,
    unit_price_pkr  TEXT,
    line_amount_pkr TEXT,
    PRIMARY KEY (run_id, row_no)
);

-- ---------- the standardisation dictionary (machine-readable) ----------
CREATE TABLE std_dictionary (
    field           TEXT NOT NULL,         -- product / category / city
    raw_variant     TEXT NOT NULL,
    canonical_value TEXT NOT NULL,
    PRIMARY KEY (field, raw_variant)
);

-- ---------- parsed: raw + canonical side by side, flags, no cleaning ----
CREATE TABLE messy_sales (
    row_no              INTEGER NOT NULL,
    run_id              TEXT NOT NULL,
    sale_id             TEXT NOT NULL,
    sale_date_raw       TEXT NOT NULL,
    sale_date_iso       TEXT,              -- ISO date when parseable
    month               TEXT,              -- YYYY-MM
    date_format         TEXT NOT NULL,     -- iso / dmy / dmon / bad
    order_id            TEXT NOT NULL,
    customer_id         TEXT NOT NULL,
    customer_name_raw   TEXT NOT NULL,
    customer_name_clean TEXT NOT NULL,     -- stripped
    phone_raw           TEXT NOT NULL,
    phone_canonical     TEXT NOT NULL,     -- 03XX-XXXXXXX
    email_raw           TEXT NOT NULL,
    email_valid         INTEGER NOT NULL,  -- 1 = matches the email pattern
    channel             TEXT NOT NULL,
    product_raw         TEXT NOT NULL,
    product_canonical   TEXT NOT NULL,     -- via the dictionary
    category_raw        TEXT NOT NULL,
    category_canonical  TEXT NOT NULL,
    city_raw            TEXT NOT NULL,
    city_canonical      TEXT NOT NULL,
    qty_raw             TEXT NOT NULL,
    qty_parsed          INTEGER,           -- NULL when blank/unparseable
    unit_price_raw      TEXT NOT NULL,
    unit_price_parsed   REAL,              -- NULL when blank/unparseable
    amount_raw          TEXT NOT NULL,
    amount_parsed       REAL,              -- NULL when blank/unparseable
    PRIMARY KEY (run_id, row_no)
);

-- ---------- clean: the file the client receives, per run ----------
CREATE TABLE clean_sales (
    sale_id         TEXT NOT NULL,
    run_id          TEXT NOT NULL,         -- week1 / week2 / week3
    sale_date       TEXT NOT NULL,         -- ISO YYYY-MM-DD
    month           TEXT NOT NULL,         -- YYYY-MM
    order_id        TEXT NOT NULL,
    customer_id     TEXT NOT NULL,
    customer_name   TEXT NOT NULL,
    phone           TEXT NOT NULL,         -- 03XX-XXXXXXX
    email           TEXT,                  -- blank when unrecoverable
    channel         TEXT NOT NULL,
    product         TEXT NOT NULL,         -- canonical
    category        TEXT NOT NULL,         -- canonical
    city            TEXT NOT NULL,         -- canonical
    qty             INTEGER NOT NULL,      -- negative = return
    unit_price_pkr  REAL NOT NULL,
    line_amount_pkr REAL NOT NULL,
    return_flag     INTEGER NOT NULL,      -- 1 = negative qty (a return)
    email_flag      TEXT NOT NULL,         -- ok / invalid_blanked
    PRIMARY KEY (run_id, sale_id)
);

-- ---------- quarantine: rows that must never be invented ----------
CREATE TABLE quarantine (
    sale_id         TEXT NOT NULL,
    run_id          TEXT NOT NULL,
    row_no          INTEGER NOT NULL,
    reason          TEXT NOT NULL,
    sale_date_raw   TEXT,
    order_id        TEXT,
    customer_id     TEXT,
    customer_name   TEXT,
    product_raw     TEXT,
    category_raw    TEXT,
    city_raw        TEXT,
    qty_raw         TEXT,
    unit_price_raw  TEXT,
    amount_raw      TEXT,
    PRIMARY KEY (run_id, sale_id)
);

-- ---------- decisions: one row per defect found and what happened -----
CREATE TABLE cleaning_decisions (
    decision_id     INTEGER NOT NULL,
    run_id          TEXT NOT NULL,
    sale_id         TEXT NOT NULL,
    month           TEXT NOT NULL,
    defect_type     TEXT NOT NULL,
    field_name      TEXT NOT NULL,
    raw_value       TEXT NOT NULL,
    clean_value     TEXT NOT NULL,
    action          TEXT NOT NULL,
    revenue_impact_pkr REAL NOT NULL,      -- money removed with the row
    PRIMARY KEY (run_id, decision_id)
);

-- ---------- data-quality scores, before vs after, per run ----------
CREATE TABLE dq_scores (
    run_id          TEXT NOT NULL,
    dimension       TEXT NOT NULL,         -- completeness / validity /
                                           -- consistency / uniqueness / overall
    before_pct      REAL NOT NULL,
    after_pct       REAL NOT NULL,
    definition      TEXT NOT NULL,
    PRIMARY KEY (run_id, dimension)
);

-- duplicate_candidates_exact, duplicate_candidates_fuzzy,
-- standardisation_audit and completeness are built by
-- sql/01_duplicate_candidates.sql … sql/03_completeness.sql.
-- run_summary is built by sql/04_run_summary.sql
-- (run from src/run_pipeline.py, after all runs complete).
