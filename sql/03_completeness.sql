-- P39 — 03_completeness.sql: which fields arrive blank, per column,
-- per run. A blank is a fact, not a defect to paper over: the
-- cleaner never fills a blank qty, price or email from thin air —
-- blank qty/price quarantines the row, a blank email stays blank in
-- the clean file.
-- Run: sqlite3 data/processed/margalla.db < sql/03_completeness.sql
-- (or via src/load_data.py).

DROP TABLE IF EXISTS completeness;

CREATE TABLE completeness AS
SELECT run_id, 'sale_id' AS column_name, COUNT(*) AS rows_checked,
       SUM(CASE WHEN sale_id = '' OR sale_id IS NULL THEN 1 ELSE 0 END)
           AS blanks FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'sale_date', COUNT(*),
       SUM(CASE WHEN sale_date = '' OR sale_date IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'order_id', COUNT(*),
       SUM(CASE WHEN order_id = '' OR order_id IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'customer_id', COUNT(*),
       SUM(CASE WHEN customer_id = '' OR customer_id IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'customer_name', COUNT(*),
       SUM(CASE WHEN customer_name = '' OR customer_name IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'phone', COUNT(*),
       SUM(CASE WHEN phone = '' OR phone IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'email', COUNT(*),
       SUM(CASE WHEN email = '' OR email IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'channel', COUNT(*),
       SUM(CASE WHEN channel = '' OR channel IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'product', COUNT(*),
       SUM(CASE WHEN product = '' OR product IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'category', COUNT(*),
       SUM(CASE WHEN category = '' OR category IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'city', COUNT(*),
       SUM(CASE WHEN city = '' OR city IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'qty', COUNT(*),
       SUM(CASE WHEN qty = '' OR qty IS NULL THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'unit_price_pkr', COUNT(*),
       SUM(CASE WHEN unit_price_pkr = '' OR unit_price_pkr IS NULL
                THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
UNION ALL SELECT run_id, 'line_amount_pkr', COUNT(*),
       SUM(CASE WHEN line_amount_pkr = '' OR line_amount_pkr IS NULL
                THEN 1 ELSE 0 END)
       FROM staging_messy GROUP BY run_id
ORDER BY run_id, column_name;
