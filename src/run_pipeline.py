"""P39 — the scheduled pipeline runner: watch folder -> clean ->
before/after report + run log.

This is the file that makes P39 different from P35. P35 cleaned
ONE file by hand. This runner does what a scheduler does every
week, with no setup repeated:

  1. Scan the watch folder (data/raw/drops) for new drops, in order.
  2. For each drop, check the run log first: the same file's
     SHA-256 already completed? Then log the attempt as
     skipped_duplicate and touch NOTHING — no second clean file,
     no double-counted revenue, no second run_history row.
     (Idempotency: re-running a drop produces identical output.)
  3. Otherwise clean it (src/clean.py, rules from
     config/cleaning_rules.yaml), write the clean CSV, and append
     the run to run_history — the persistent run log.
  4. After all drops: build sql/04_run_summary.sql and write
     outputs/run_history.json, outputs/defects.csv and
     outputs/cleaning_decisions.csv (all runs, one register).

In production this file is what the scheduler calls: a cron job
(or Windows Task Scheduler) runs `python3 src/run_pipeline.py`
every Monday morning, and the client drops the new file in the
watch folder. The runner itself holds no daemon and no clock —
docs/runbook.md shows the two-line scheduler setup. That is an
honest limit, stated in the README too: this pack simulates the
scheduled runs; the scheduler is the client's (or the tier-3
setup's) two-line job.

Usage:  python3 src/run_pipeline.py
"""
import csv
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "margalla.db"
OUT = ROOT / "outputs"
DROPS = ROOT / "data" / "raw" / "drops"

sys.path.insert(0, str(ROOT / "src"))
from clean import clean_run, load_rules  # noqa: E402


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now().isoformat(timespec="seconds")


def main():
    rules = load_rules()
    rules_version = str(rules["rules_version"])
    watch = ROOT / rules["watch_folder"]
    pattern = rules["file_pattern"]
    # file_pattern is "sales_week*_SAMPLE.csv" — glob it, in week order.
    def week_no(path):
        m = re.search(r"week(\d+)", path.name)
        return int(m.group(1)) if m else 0
    drop_files = sorted(watch.glob(pattern), key=week_no)
    if not drop_files:
        print(f"no drops in the watch folder: {watch}")
        return 0

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    try:
        cleaned, skipped = [], []
        for drop in drop_files:
            run_id = drop.stem.replace("sales_", "").replace("_SAMPLE", "")
            file_hash = sha256_of(drop)
            existing = conn.execute(
                "SELECT run_id FROM run_history WHERE file_sha256 = ? "
                "AND status = 'completed'", (file_hash,)).fetchone()
            if existing:
                conn.execute(
                    "INSERT INTO run_attempts (run_id, drop_file, "
                    "file_sha256, outcome, note, attempted_at) "
                    "VALUES (?, ?, ?, 'skipped_duplicate', ?, ?)",
                    (run_id, drop.name, file_hash,
                     f"already completed as {existing['run_id']} — "
                     "no re-clean, no double-count", now()))
                conn.commit()
                skipped.append(run_id)
                print(f"{run_id}: SKIP — already completed "
                      f"(sha256 {file_hash[:12]}…), logged as "
                      "skipped_duplicate")
                continue
            started = now()
            stats = clean_run(conn, run_id, rules)
            finished = now()
            conn.execute(
                """INSERT INTO run_history
                   (run_id, drop_file, file_sha256, rules_version, status,
                    rows_in, rows_clean, duplicates_removed,
                    rows_quarantined, total_defects, revenue_before_pkr,
                    revenue_after_pkr, duplicate_revenue_pkr,
                    dq_before_pct, dq_after_pct, cleaned_file_sha256,
                    started_at, finished_at)
                   VALUES (?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?,
                           ?, ?, ?, ?, ?, ?)""",
                (run_id, drop.name, file_hash, rules_version,
                 stats["rows_in"], stats["rows_clean"],
                 stats["duplicates_removed"], stats["rows_quarantined"],
                 stats["total_defects"], stats["revenue_before_pkr"],
                 stats["revenue_after_pkr"],
                 stats["duplicate_revenue_pkr"],
                 stats["dq_before_pct"], stats["dq_after_pct"],
                 stats["cleaned_file_sha256"], started, finished))
            conn.execute(
                "INSERT INTO run_attempts (run_id, drop_file, file_sha256,"
                " outcome, note, attempted_at) "
                "VALUES (?, ?, ?, 'cleaned', ?, ?)",
                (run_id, drop.name, file_hash,
                 f"{stats['rows_in']} rows in -> {stats['rows_clean']} "
                 f"clean, {stats['total_defects']} defects, DQ "
                 f"{stats['dq_before_pct']}% -> {stats['dq_after_pct']}%",
                 finished))
            conn.commit()
            cleaned.append(stats)
            print(f"{run_id}: {stats['rows_in']} rows in -> "
                  f"{stats['rows_clean']} clean "
                  f"(+ {stats['duplicates_removed']} duplicates removed, "
                  f"{stats['rows_quarantined']} quarantined)")
            print(f"  defects: {stats['total_defects']} | revenue before "
                  f"PKR {stats['revenue_before_pkr']:,.2f} | after "
                  f"PKR {stats['revenue_after_pkr']:,.2f} | DQ "
                  f"{stats['dq_before_pct']}% -> {stats['dq_after_pct']}%")

        # ---- run summary + the machine-readable run history ----
        with open(ROOT / "sql" / "04_run_summary.sql") as f:
            conn.executescript(f.read())
        conn.commit()

        runs = [dict(r) for r in conn.execute(
            "SELECT * FROM run_history ORDER BY run_id")]
        summary = [dict(r) for r in conn.execute(
            "SELECT * FROM run_summary ORDER BY run_id")]
        attempts = [dict(r) for r in conn.execute(
            "SELECT * FROM run_attempts ORDER BY attempt_id")]
        decisions = [dict(r) for r in conn.execute(
            "SELECT * FROM cleaning_decisions "
            "ORDER BY run_id, decision_id")]
        dq = [dict(r) for r in conn.execute(
            "SELECT * FROM dq_scores ORDER BY run_id, dimension")]

        OUT.mkdir(parents=True, exist_ok=True)
        with open(OUT / "defects.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=[
                "run_id", "defect_type", "sale_id", "month", "field",
                "raw_value", "clean_value", "action",
                "revenue_impact_pkr"])
            w.writeheader()
            for d in decisions:
                w.writerow({
                    "run_id": d["run_id"], "defect_type": d["defect_type"],
                    "sale_id": d["sale_id"], "month": d["month"],
                    "field": d["field_name"],
                    "raw_value": d["raw_value"],
                    "clean_value": d["clean_value"], "action": d["action"],
                    "revenue_impact_pkr": d["revenue_impact_pkr"]})
        with open(OUT / "cleaning_decisions.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=[
                "run_id", "decision_id", "sale_id", "month", "defect_type",
                "field_name", "raw_value", "clean_value", "action",
                "revenue_impact_pkr"])
            w.writeheader()
            for d in decisions:
                w.writerow({k: d[k] for k in w.fieldnames})

        history = {
            "client": "Margalla Traders, Islamabad (SAMPLE — fictional "
                      "general store)",
            f"period": f"{len(runs)} weekly drops",
            "service": "P39 Data Cleansing Automation Pack — the "
                       "scheduled pipeline: watch folder -> clean -> "
                       "before/after report + run log. P35 proved the "
                       "one-off service; P39 is the automated follow-on.",
            "rules_version": rules_version,
            "runs": runs,
            "run_summary": summary,
            "dq_scores": dq,
            "attempts": attempts,
            "totals": {
                "runs_completed": len(runs),
                "attempts_logged": len(attempts),
                "runs_skipped_duplicate": len(
                    [a for a in attempts
                     if a["outcome"] == "skipped_duplicate"]),
                "rows_in": sum(r["rows_in"] for r in runs),
                "rows_clean": sum(r["rows_clean"] for r in runs),
                "duplicates_removed": sum(r["duplicates_removed"]
                                          for r in runs),
                "rows_quarantined": sum(r["rows_quarantined"]
                                        for r in runs),
                "total_defects": sum(r["total_defects"] for r in runs),
                "revenue_before_pkr": round(
                    sum(r["revenue_before_pkr"] for r in runs), 2),
                "revenue_after_pkr": round(
                    sum(r["revenue_after_pkr"] for r in runs), 2),
                "duplicate_revenue_pkr": round(
                    sum(r["duplicate_revenue_pkr"] for r in runs), 2),
            },
        }
        with open(OUT / "run_history.json", "w") as f:
            json.dump(history, f, indent=2)
        print(f"\nruns completed this invocation: "
              f"{[s['run_id'] for s in cleaned] or 'none'}")
        print(f"runs skipped (already done): {skipped or 'none'}")
        print(f"run_history.json: {len(runs)} completed runs, "
              f"{len(attempts)} attempts logged")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
