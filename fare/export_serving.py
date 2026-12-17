"""Write serving-side artifacts next to the model files.

models/<v>/sched_offsets.parquet : (era, train_number, station_code, sched_min) minutes from
                                  the run's start-date midnight IST, latest run per era.
models/<v>/history_last7.parquet : NTES-config last 7 delays per (train, station, kind) with
                                  visible_at, for SnapshotHistory in the risk Lambda.
models/<v>/timetable_*.parquet  : copies of the NTES timetable for validation/alternatives.
Usage: python -m fare.export_serving baseline-v1
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import sys

import pandas as pd

from .config import IST, PROCESSED, ROOT
from .history import delay_series


def main(version: str) -> None:
    out = ROOT / "models" / version
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    se["era"] = se["source"]
    latest = se.groupby(["era", "train_number"])["start_date"].transform("max")
    x = se[se["start_date"] == latest].copy()
    ref = x["sched_dep"].fillna(x["sched_arr"])
    start = pd.to_datetime(x["start_date"]).dt.tz_localize(IST)
    x["sched_min"] = ((ref - start).dt.total_seconds() / 60).round().astype(int)
    x[["era", "train_number", "station_code", "sched_min"]].drop_duplicates(
        ["era", "train_number", "station_code"]).to_parquet(out / "sched_offsets.parquet", index=False)

    n = se[(se["source"] == "ntes") & (se["status"] == "completed")]
    parts = []
    for kind in ("arr", "dep"):
        s = delay_series(n, kind).assign(kind=kind)
        s = s.sort_values("start_date").groupby(["train_number", "station_code"]).tail(7)
        parts.append(s)
    pd.concat(parts).to_parquet(out / "history_last7.parquet", index=False)
    for f in ("timetable_stops.parquet", "timetable_trains.parquet"):
        shutil.copy(PROCESSED / f, out / f)

    man = json.loads((out / "manifest.json").read_text())
    man["files"] = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in sorted(out.iterdir()) if f.name != "manifest.json"}
    man["history_as_of"] = str(max(n["start_date"]))
    man["timetable_version"] = pd.read_parquet(out / "timetable_stops.parquet")["timetable_version"].iloc[0]
    (out / "manifest.json").write_text(json.dumps(man, indent=2))
    print("exported", sorted(man["files"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline-v1")
