-- P39 — 04_run_summary.sql: the run-history summary, per run plus
-- the overall row. "Before" is the drop as received (all rows,
-- duplicates counted, quarantined rows contributing nothing because
-- their amounts are blank); "after" is the clean file for that run.
-- The difference between the two columns is exactly the revenue
-- removed with the duplicate rows — the money bridge, per run.
-- The DQ columns come from dq_scores (written by src/clean.py).
-- Run: sqlite3 data/processed/margalla.db < sql/04_run_summary.sql
-- (or via src/run_pipeline.py, after all runs complete).

DROP TABLE IF EXISTS run_summary;

CREATE TABLE run_summary AS
SELECT
    h.run_id,
    h.rows_in,
    h.rows_clean,
    h.duplicates_removed,
    h.rows_quarantined,
    h.total_defects,
    h.revenue_before_pkr,
    h.revenue_after_pkr,
    h.duplicate_revenue_pkr,
    ROUND(100.0 * h.duplicate_revenue_pkr
          / NULLIF(h.revenue_before_pkr, 0), 2) AS revenue_removed_pct,
    h.dq_before_pct,
    h.dq_after_pct,
    ROUND(h.dq_after_pct - h.dq_before_pct, 2) AS dq_gain_pct_points
FROM run_history h
ORDER BY h.run_id;

INSERT INTO run_summary
SELECT
    'TOTAL',
    (SELECT SUM(rows_in) FROM run_history),
    (SELECT SUM(rows_clean) FROM run_history),
    (SELECT SUM(duplicates_removed) FROM run_history),
    (SELECT SUM(rows_quarantined) FROM run_history),
    (SELECT SUM(total_defects) FROM run_history),
    (SELECT ROUND(SUM(revenue_before_pkr), 2) FROM run_history),
    (SELECT ROUND(SUM(revenue_after_pkr), 2) FROM run_history),
    (SELECT ROUND(SUM(duplicate_revenue_pkr), 2) FROM run_history),
    (SELECT ROUND(100.0 * SUM(duplicate_revenue_pkr)
          / NULLIF(SUM(revenue_before_pkr), 0), 2) FROM run_history),
    (SELECT ROUND(AVG(dq_before_pct), 2) FROM run_history),
    (SELECT ROUND(AVG(dq_after_pct), 2) FROM run_history),
    (SELECT ROUND(AVG(dq_after_pct) - AVG(dq_before_pct), 2)
     FROM run_history);
