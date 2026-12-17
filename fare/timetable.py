"""Timetable from the NTES config (V4.1 A7).

Per train: stops in seq order from the latest observed run, day_offset from scheduled
timestamps, timetable_version, operating weekdays, last_seen_running and verified.
"""
from __future__ import annotations

import datetime as dt
import hashlib

import pandas as pd

from .config import IST

LOOKBACK_DAYS = 28
MIN_RUNS_VERIFIED = 4
WEEKDAY_MIN_SEEN = 2
OBSERVED_STATUSES = ("completed", "partially_cancelled", "diverted", "incomplete")


def day_offset_from_times(times: list[dt.time | None]) -> list[int]:
    """Heuristic in V4.1: a scheduled time earlier than the previous stop's adds a day."""
    off, out, prev = 0, [], None
    for t in times:
        if t is not None and prev is not None and t < prev:
            off += 1
        out.append(off)
        if t is not None:
            prev = t
    return out


def build_timetable(se: pd.DataFrame, as_of: dt.date | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (stops, trains). `se` is stop_events; only source == 'ntes' is used."""
    n = se[(se["source"] == "ntes")].copy()
    if as_of is None:
        as_of = max(n["start_date"])
    lo = as_of - dt.timedelta(days=LOOKBACK_DAYS - 1)
    recent = n[(n["start_date"] >= lo) & (n["start_date"] <= as_of)]
    ran = recent[recent["status"].isin(OBSERVED_STATUSES)]

    trains, stops = [], []
    for tn, g in ran.groupby("train_number"):
        runs = sorted(g["start_date"].unique())
        seqs = {d: tuple(g.loc[g["start_date"] == d].sort_values("seq")["station_code"]) for d in runs}
        latest = runs[-1]
        latest_order = seqs[latest]
        same_order = sum(1 for d in runs if seqs[d] == latest_order)
        wd_counts = pd.Series([d.weekday() for d in runs]).value_counts()
        weekdays = sorted(int(w) for w, c in wd_counts.items() if c >= WEEKDAY_MIN_SEEN)
        lr = g[g["start_date"] == latest].sort_values("seq")
        seq_ok = lr["seq"].is_monotonic_increasing and lr["seq"].is_unique
        verified = bool(len(runs) >= MIN_RUNS_VERIFIED and same_order >= 2 and seq_ok)
        start = pd.Timestamp(latest).tz_localize(IST)
        ref = lr["sched_dep"].fillna(lr["sched_arr"])
        offs_ts = ((ref.dt.tz_convert(IST).dt.normalize() - start).dt.days).tolist()
        tod = [None if pd.isna(t) else t.tz_convert(IST).time() for t in ref]
        offs_h = day_offset_from_times(tod)
        for (_, r), o, oh in zip(lr.iterrows(), offs_ts, offs_h):
            def tod_min(x):
                return None if pd.isna(x) else int(x.tz_convert(IST).hour * 60 + x.tz_convert(IST).minute)
            arr_off = None if pd.isna(r["sched_arr"]) else int((r["sched_arr"].tz_convert(IST).normalize() - start).days)
            dep_off = None if pd.isna(r["sched_dep"]) else int((r["sched_dep"].tz_convert(IST).normalize() - start).days)
            stops.append({
                "train_number": tn, "seq": int(r["seq"]), "station_code": r["station_code"],
                "sched_arr_min": tod_min(r["sched_arr"]), "sched_dep_min": tod_min(r["sched_dep"]),
                "arr_day_offset": arr_off, "dep_day_offset": dep_off,
                "day_offset": int(o), "day_offset_heuristic": int(oh),
                "is_origin": bool(pd.isna(r["sched_arr"])), "is_destination": bool(pd.isna(r["sched_dep"])),
            })
        trains.append({
            "train_number": tn, "train_name": lr["train_name"].iloc[0], "category": lr["category"].iloc[0],
            "runs_28d": len(runs), "operating_weekdays": weekdays, "last_seen_running": latest,
            "same_order_runs": same_order, "verified": verified,
        })
    stops_df, trains_df = pd.DataFrame(stops), pd.DataFrame(trains)
    h = hashlib.sha256(pd.util.hash_pandas_object(stops_df, index=False).values.tobytes()).hexdigest()[:12]
    version = f"ntes-{as_of.isoformat()}-{h}"
    stops_df["timetable_version"] = version
    trains_df["timetable_version"] = version
    return stops_df, trains_df
