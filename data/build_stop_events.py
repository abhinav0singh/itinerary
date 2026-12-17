"""Build data/processed/stop_events.parquet for corridor trains (both configs).

Usage: python data/build_stop_events.py
Outputs: data/processed/stop_events.parquet, reports/stop_events_checks.json,
         reports/corridor_codes.json, eval/feed_q.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import duckdb  # noqa: E402

from fare.config import KAGGLE_GLOB, NTES_GLOB, PROCESSED, ROOT, stations  # noqa: E402
from fare.data_contracts import (check_runs, corridor_trains, load_raw,  # noqa: E402
                                 missing_report_share, normalise)

EXPECTED_COLUMNS = {
    "train_number", "train_name", "category", "start_date", "status", "seq", "station_code",
    "scheduled_arrival", "scheduled_departure", "actual_arrival", "actual_departure",
    "arrival_reported", "departure_reported", "arrival_delay_min", "departure_delay_min",
    "run_quality"}


def main() -> None:
    con = duckdb.connect()
    for name, g in (("kaggle", KAGGLE_GLOB), ("ntes", NTES_GLOB)):
        cols = {r[0] for r in con.sql(f"describe select * from read_parquet('{g}')").fetchall()}
        if cols != EXPECTED_COLUMNS:
            raise SystemExit(f"STOP: {name} columns differ from the card: {sorted(cols ^ EXPECTED_COLUMNS)}")
    codes = {}
    for name, g in (("kaggle", KAGGLE_GLOB), ("ntes", NTES_GLOB)):
        r = con.sql(f"""select station_code, count(distinct train_number) from read_parquet('{g}')
                        where station_code in {tuple(stations())} group by 1""").fetchall()
        codes[name] = dict(r)
    missing = [s for s in stations() for n in codes if s not in codes[n]]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "corridor_codes.json").write_text(json.dumps(
        {"trains_per_code": codes, "missing": missing}, indent=2))
    if missing:
        raise SystemExit(f"STOP: corridor codes missing from data: {missing}")

    trains = corridor_trains(con)
    raw = load_raw(trains, con)
    se, rep = check_runs(normalise(raw))
    rep["corridor_trains"] = len(trains)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    se.to_parquet(PROCESSED / "stop_events.parquet", index=False)
    (ROOT / "reports" / "stop_events_checks.json").write_text(json.dumps(rep, indent=2, default=str))
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / "feed_q.json").write_text(json.dumps(missing_report_share(se), indent=2))
    print(json.dumps(rep, indent=2, default=str))


if __name__ == "__main__":
    main()
