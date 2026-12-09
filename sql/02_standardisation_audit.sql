-- P39 — 02_standardisation_audit.sql: how much of each drop is
-- already in canonical form, per field, per run. Counts the file AS
-- RECEIVED (duplicates included), so the product/date/amount rows
-- below run higher than the planted counts — each fuzzy duplicate
-- carries a variant product, a DD/MM/YYYY date and an "Rs. 1,500"
-- amount. The cleaner counts defects on the surviving rows only,
-- after dedupe; this audit counts the file.
-- Run: sqlite3 data/processed/margalla.db < sql/02_standardisation_audit.sql
-- (or via src/load_data.py).

DROP TABLE IF EXISTS standardisation_audit;

CREATE TABLE standardisation_audit AS
SELECT run_id, 'product' AS field, COUNT(*) AS rows_checked,
       SUM(CASE WHEN product_raw != product_canonical THEN 1 ELSE 0 END)
           AS rows_non_canonical
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'category', COUNT(*),
       SUM(CASE WHEN category_raw != category_canonical THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'city', COUNT(*),
       SUM(CASE WHEN city_raw != city_canonical THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'customer_name (whitespace)', COUNT(*),
       SUM(CASE WHEN customer_name_raw != customer_name_clean
                THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'phone', COUNT(*),
       SUM(CASE WHEN phone_raw != phone_canonical THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'email (invalid, non-blank)', COUNT(*),
       SUM(CASE WHEN email_raw != '' AND email_valid = 0 THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'sale_date (not ISO)', COUNT(*),
       SUM(CASE WHEN date_format != 'iso' THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'line_amount_pkr (as text)', COUNT(*),
       SUM(CASE WHEN amount_raw LIKE '%Rs.%' OR amount_raw LIKE '%,%'
                THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
UNION ALL
SELECT run_id, 'qty (as text)', COUNT(*),
       SUM(CASE WHEN qty_raw != '' AND qty_raw GLOB '*[^0-9-]*'
                THEN 1 ELSE 0 END)
FROM messy_sales GROUP BY run_id
ORDER BY run_id, field;
