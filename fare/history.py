"""Point-in-time delay history: last-N-run medians without leakage.

Semantics match the replay engine's HistoryView: a stop row is visible at time t only if
all its actual times are strictly before t, and never a run of the same train whose
start_date is >= the queried run's start_date.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

N_RUNS = 7
MIN_RUNS = 3


def delay_series(se: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Rows (train_number, station_code, start_date, visible_at, delay) for one event kind."""
    col_a, col_d = ("act_arr", "arr_delay_min") if kind == "arr" else ("act_dep", "dep_delay_min")
    x = se[se[col_a].notna() & se[col_d].notna()]
    vis = x[["act_arr", "act_dep"]].max(axis=1)
    x = x.reset_index(drop=True)
    vis = vis.reset_index(drop=True)
    return pd.DataFrame({"train_number": x["train_number"].values, "station_code": x["station_code"].values,
                         "start_date": x["start_date"].values, "visible_at": vis.dt.tz_convert("UTC").reset_index(drop=True),
                         "delay": x[col_d].astype(float).values})


def last_n_median(series: pd.DataFrame, queries: pd.DataFrame, n: int = N_RUNS) -> pd.DataFrame:
    """For each query (train_number, station_code, t, run_start_date) return med, n_runs, newest_visible_at.

    Uses runs ordered by start_date; the window ends at the latest run visible before t
    with start_date < run_start_date.
    """
    s = series.sort_values(["train_number", "station_code", "start_date"]).reset_index(drop=True)
    g = s.groupby(["train_number", "station_code"], sort=False)["delay"]
    s["med"] = g.transform(lambda v: v.rolling(n, min_periods=1).median())
    s["cnt"] = g.cumcount() + 1
    s["cnt"] = s["cnt"].clip(upper=n)
    # visibility must be monotone in start_date within a series for asof on start order;
    # we enforce it with a running max so a late-visible older run blocks newer ones.
    s["vis_cum"] = s.groupby(["train_number", "station_code"], sort=False)["visible_at"].cummax().astype(
        "datetime64[us, UTC]")
    q = queries.copy()
    q["_t"] = pd.to_datetime(q["t"]).dt.tz_convert("UTC").astype("datetime64[us, UTC]")
    q["_i"] = np.arange(len(q))
    out = pd.merge_asof(q.sort_values("_t"), s.sort_values("vis_cum")[["train_number", "station_code", "vis_cum",
                        "start_date", "med", "cnt"]].rename(columns={"start_date": "hist_start"}),
                        left_on="_t", right_on="vis_cum", by=["train_number", "station_code"],
                        direction="backward", allow_exact_matches=False)
    bad = out["hist_start"].notna() & (pd.to_datetime(out["hist_start"]) >= pd.to_datetime(out["run_start_date"]))
    if bad.any():
        raise AssertionError("history window reached a run not older than the queried run")
    out = out.sort_values("_i")
    med = out["med"].where(out["cnt"] >= MIN_RUNS)
    return pd.DataFrame({"med7": med.values, "n_runs": out["cnt"].fillna(0).astype(int).values,
                         "newest_visible_at": out["vis_cum"].values}, index=queries.index)
