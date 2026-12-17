"""stop_events builder and contract checks (V4 'Dataset schemas and data contracts').

Checks fail rows out of the table; they never fix them. Whole runs are dropped when
any stop fails, and every drop is counted in the check report.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from .config import IST, KAGGLE_GLOB, NTES_GLOB, corridor, stations, change_stations

DELAY_MIN, DELAY_MAX = -120, 1440

STOP_EVENTS_COLUMNS = [
    "train_number", "start_date", "seq", "station_code",
    "sched_arr", "sched_dep", "act_arr", "act_dep",
    "arr_delay_min", "dep_delay_min", "arr_reported", "dep_reported",
    "source", "category", "status", "run_quality", "train_name",
]


def corridor_trains(con: duckdb.DuckDBPyConnection | None = None) -> list[str]:
    """Trains that stop at >= min_corridor_stops corridor stations incl. >= 1 change station."""
    con = con or duckdb.connect()
    rule = corridor()["corridor_train_rule"]
    st, ch = tuple(stations()), tuple(change_stations())
    q = f"""
    with s as (
      select train_number, station_code from read_parquet('{KAGGLE_GLOB}')
        where station_code in {st}
      union
      select train_number, station_code from read_parquet('{NTES_GLOB}')
        where station_code in {st})
    select train_number from s group by 1
    having count(distinct station_code) >= {rule['min_corridor_stops']}
       and count(distinct case when station_code in {ch} then station_code end) >= {rule['min_change_stops']}
    order by 1"""
    return [r[0] for r in con.sql(q).fetchall()]


def load_raw(trains: list[str], con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    con = con or duckdb.connect()
    con.execute("SET TimeZone='Asia/Kolkata'")
    parts = []
    for src, glob in (("kaggle", KAGGLE_GLOB), ("ntes", NTES_GLOB)):
        con.register("trains_df", pd.DataFrame({"t": trains}))
        df = con.sql(f"""
          select * from read_parquet('{glob}')
          where train_number in (select t from trains_df)""").df()
        df["source"] = src
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


def normalise(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns={
        "scheduled_arrival": "sched_arr", "scheduled_departure": "sched_dep",
        "actual_arrival": "act_arr", "actual_departure": "act_dep",
        "arrival_delay_min": "arr_delay_min", "departure_delay_min": "dep_delay_min",
        "arrival_reported": "arr_reported", "departure_reported": "dep_reported",
    })
    df["train_number"] = df["train_number"].astype(str).str.zfill(5)
    df["start_date"] = pd.to_datetime(df["start_date"]).dt.date
    for c in ("sched_arr", "sched_dep", "act_arr", "act_dep"):
        s = pd.to_datetime(df[c])
        if s.dt.tz is None:
            raise ValueError(f"{c} is not timezone-aware; spec says IST +05:30")
        df[c] = s.dt.tz_convert(IST)
    df["seq"] = df["seq"].astype("int16")
    df["category"] = df["category"].fillna("").astype(str)
    return df[STOP_EVENTS_COLUMNS]


def check_runs(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Apply contract checks; drop failing runs whole; return (clean, report)."""
    report: dict = {"rows_in": int(len(df)),
                    "runs_in": int(df.groupby(["source", "train_number", "start_date"]).ngroups)}
    run_key = ["source", "train_number", "start_date"]
    bad = pd.Series(False, index=df.index)

    # 1. unique key per source (train, start_date, seq)
    dup = df.duplicated(run_key + ["seq"], keep=False)
    report["fail_duplicate_key_rows"] = int(dup.sum())
    bad |= dup

    # 2. delay range
    for c in ("arr_delay_min", "dep_delay_min"):
        v = df[c].astype("float")
        out = v.notna() & ((v < DELAY_MIN) | (v > DELAY_MAX))
        report[f"fail_{c}_range_rows"] = int(out.sum())
        bad |= out

    # 3. actual times non-decreasing along seq (arr<=dep at a stop, dep<=next arr)
    d = df.sort_values(run_key + ["seq"])
    ev = pd.concat([
        d[run_key + ["seq"]].assign(k=0, t=d["act_arr"]),
        d[run_key + ["seq"]].assign(k=1, t=d["act_dep"]),
    ]).dropna(subset=["t"]).sort_values(run_key + ["seq", "k"])
    prev = ev.groupby(run_key)["t"].shift()
    back = ev.loc[prev.notna() & (ev["t"] < prev), run_key].drop_duplicates()
    report["fail_actual_backwards_runs"] = int(len(back))

    # 4. scheduled times non-decreasing along seq
    evs = pd.concat([
        d[run_key + ["seq"]].assign(k=0, t=d["sched_arr"]),
        d[run_key + ["seq"]].assign(k=1, t=d["sched_dep"]),
    ]).dropna(subset=["t"]).sort_values(run_key + ["seq", "k"])
    prevs = evs.groupby(run_key)["t"].shift()
    sback = evs.loc[prevs.notna() & (evs["t"] < prevs), run_key].drop_duplicates()
    report["fail_sched_backwards_runs"] = int(len(sback))

    bad_runs = pd.concat([df.loc[bad, run_key].drop_duplicates(), back, sback]).drop_duplicates()
    mark = df.set_index(run_key).index.isin(bad_runs.set_index(run_key).index)
    clean = df.loc[~mark].sort_values(run_key + ["seq"]).reset_index(drop=True)
    report["runs_dropped"] = int(len(bad_runs))
    report["rows_out"] = int(len(clean))
    report["runs_out"] = int(clean.groupby(run_key).ngroups)
    report["by_source"] = {s: {"runs": int(g.groupby(run_key).ngroups), "rows": int(len(g))}
                           for s, g in clean.groupby("source")}
    return clean, report


def missing_report_share(se: pd.DataFrame) -> dict:
    """q for the replay simulator: share of arr_reported == False at corridor stops,
    NTES config, completed runs, non-origin stops."""
    m = (se["source"] == "ntes") & (se["status"] == "completed") & se["station_code"].isin(stations()) \
        & se["sched_arr"].notna() & se["arr_reported"].notna()
    x = se.loc[m]
    out = {"definition": "share of arrival_reported == false, NTES config, completed runs, "
                         "corridor stations, stops with a scheduled arrival",
           "pooled": {"q": float((~x["arr_reported"].astype(bool)).mean()), "n": int(len(x))},
           "by_station": {}}
    for s, g in x.groupby("station_code"):
        out["by_station"][s] = {"q": float((~g["arr_reported"].astype(bool)).mean()), "n": int(len(g))}
    return out
