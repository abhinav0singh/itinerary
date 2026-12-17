"""Point-in-time features per horizon (V4 'FARE model specification' 1).

Target rows: one per (run, corridor station, kind) where kind is 'arr' (arrival delay at a
non-origin stop) or 'dep' (departure delay at the train's origin). Prediction time t:
  H3: scheduled event - 96 h      H1: scheduled event - 36 h
  H0: scheduled event - U(0.5, 12) h  (seeded), with a simulated live reading
Every feature uses only events visible strictly before t:
  * last-7-run median delay at (train, station, kind)           [fare.history]
  * corridor stress: mean arrival delay of all corridor-train arrivals at this station and
    over the whole corridor, visible in (t-24h, t)
  * calendar, category, scheduled minutes from origin, stop index, time of day
  * H0 only: latest simulated live reading of this run at an earlier stop
    (report = actual + L, L ~ U(5, 30) min, dropped with prob q), its age and the
    scheduled hours from that stop to the target.
Weather features are added only after G3 (fogproxy).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import stations
from .history import delay_series, last_n_median

HORIZON_OFFSET_H = {"H3": 96.0, "H1": 36.0}
H0_RANGE_H = (0.5, 12.0)
LAT_RANGE_MIN = (5.0, 30.0)
CAT_GROUP = {"RAJ": "premium", "SHT": "premium", "VNDB": "premium", "GBR": "premium", "DRNT": "premium",
             "SUF": "superfast", "MEX": "express", "PAS": "passenger", "MEMU": "passenger", "DEMU": "passenger"}
FEATURES = ["med7", "n_hist", "stress_station_24h", "stress_station_n", "stress_corridor_24h",
            "stress_corridor_n", "doy_sin", "doy_cos", "weekday", "tod_min", "sched_min_from_origin",
            "stop_idx", "cat_code", "kind_dep"]
LIVE_FEATURES = ["live_delay", "live_age_min", "hrs_to_target", "has_live"]
CAT_CODES = {"premium": 0, "superfast": 1, "express": 2, "passenger": 3, "other": 4}


def target_rows(se: pd.DataFrame, source: str = "kaggle") -> pd.DataFrame:
    x = se[(se["source"] == source) & (se["status"] == "completed") & se["station_code"].isin(stations())].copy()
    origin = x["sched_arr"].isna()
    first = se[(se["source"] == source)].groupby(["train_number", "start_date"])["sched_dep"].transform("min")
    x["origin_dep"] = first.loc[x.index]
    x["stop_idx"] = x["seq"].astype(int)
    rows = []
    a = x[~origin & x["arr_delay_min"].notna()].assign(kind="arr", sched_event=lambda d: d["sched_arr"],
                                                       act_event=lambda d: d["act_arr"],
                                                       delay=lambda d: d["arr_delay_min"].astype(float))
    d = x[origin & x["dep_delay_min"].notna()].assign(kind="dep", sched_event=lambda d: d["sched_dep"],
                                                      act_event=lambda d: d["act_dep"],
                                                      delay=lambda d: d["dep_delay_min"].astype(float))
    for p in (a, d):
        rows.append(p[["train_number", "start_date", "seq", "station_code", "category", "kind", "sched_event",
                       "act_event", "origin_dep", "stop_idx", "delay"]])
    out = pd.concat(rows, ignore_index=True)
    out["sched_min_from_origin"] = (out["sched_event"] - out["origin_dep"]).dt.total_seconds() / 60
    return out


def _stress(events: pd.DataFrame, q: pd.DataFrame, by: list[str] | None, window_h: float = 24.0):
    """Mean delay of events visible in (t - window, t) via cumulative sums + asof."""
    ev = events.sort_values("visible_at").copy()
    keys = by or []
    if keys:
        g = ev.groupby(keys, sort=False)
        ev["cs"], ev["cn"] = g["delay"].cumsum(), g.cumcount() + 1
    else:
        ev["cs"], ev["cn"] = ev["delay"].cumsum(), np.arange(1, len(ev) + 1)
    ev = ev[keys + ["visible_at", "cs", "cn"]]

    def at(tcol):
        qq = q[keys + [tcol]].copy()
        qq["_i"] = np.arange(len(qq))
        m = pd.merge_asof(qq.sort_values(tcol), ev, left_on=tcol, right_on="visible_at",
                          by=keys or None, direction="backward", allow_exact_matches=False)
        m = m.sort_values("_i")
        return m["cs"].fillna(0).to_numpy(), m["cn"].fillna(0).to_numpy()

    s1, n1 = at("_t")
    s0, n0 = at("_t0")
    n = n1 - n0
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(n > 0, (s1 - s0) / np.maximum(n, 1), np.nan)
    return mean, n


def simulate_reports(se: pd.DataFrame, q_missing: float, seed: int) -> pd.DataFrame:
    """Simulated provider reports for every stop event: report_time = actual + L."""
    rng = np.random.default_rng(seed)
    parts = []
    for kind, col, dcol in (("arr", "act_arr", "arr_delay_min"), ("dep", "act_dep", "dep_delay_min")):
        x = se[se[col].notna() & se[dcol].notna()]
        L = rng.uniform(*LAT_RANGE_MIN, size=len(x))
        keep = rng.random(len(x)) >= q_missing
        parts.append(pd.DataFrame({
            "train_number": x["train_number"].values, "start_date": x["start_date"].values,
            "seq": x["seq"].values, "station_code": x["station_code"].values,
            "sched": (x["sched_dep"] if kind == "dep" else x["sched_arr"]).dt.tz_convert("UTC").astype(
                "datetime64[us, UTC]").reset_index(drop=True),
            "report_time": (x[col] + pd.to_timedelta(L, unit="m")).dt.tz_convert("UTC").astype("datetime64[us, UTC]").reset_index(drop=True),
            "delay": x[dcol].astype(float).values})[keep])
    return pd.concat(parts, ignore_index=True)


def add_live(rows: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """Latest simulated report of the same run at an earlier stop, visible before t."""
    q = rows[["train_number", "start_date", "seq", "_t", "sched_event"]].copy()
    q["_i"] = np.arange(len(q))
    m = q.merge(reports, on=["train_number", "start_date"], suffixes=("", "_r"))
    m = m[(m["seq_r"] < m["seq"]) & (m["report_time"] < m["_t"])]
    m = m.sort_values(["_i", "report_time"]).groupby("_i").tail(1).set_index("_i")
    out = rows.copy()
    idx = np.arange(len(rows))
    live = m.reindex(idx)
    out["live_delay"] = live["delay"].to_numpy()
    t = pd.Series(rows["_t"].to_numpy(), dtype="datetime64[us, UTC]")
    tgt = pd.Series(rows["sched_event"].dt.tz_convert("UTC").to_numpy(), dtype="datetime64[us, UTC]")
    rep = pd.Series(live["report_time"].to_numpy(), dtype="datetime64[us, UTC]")
    sch = pd.Series(live["sched"].to_numpy(), dtype="datetime64[us, UTC]")
    out["live_age_min"] = ((t - rep).dt.total_seconds() / 60).to_numpy()
    out["hrs_to_target"] = ((tgt - sch).dt.total_seconds() / 3600).to_numpy()
    out["has_live"] = live["delay"].notna().astype(int).to_numpy()
    return out


def build(se: pd.DataFrame, rows: pd.DataFrame, horizon: str, seed: int = 0, q_missing: float = 0.0,
          reports: pd.DataFrame | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    r = rows.copy()
    if horizon == "H0":
        off = rng.uniform(*H0_RANGE_H, size=len(r))
    else:
        off = np.full(len(r), HORIZON_OFFSET_H[horizon])
    if "t_override" in r:
        r["_t"] = pd.to_datetime(r["t_override"]).dt.tz_convert("UTC").astype("datetime64[us, UTC]")
        off = ((r["sched_event"].dt.tz_convert("UTC").astype("datetime64[us, UTC]") - r["_t"])
               .dt.total_seconds() / 3600).to_numpy()
    else:
        r["_t"] = (r["sched_event"] - pd.to_timedelta(off, unit="h")).dt.tz_convert("UTC").astype("datetime64[us, UTC]")
    # a row whose event already happened by t is not a prediction (early arrivals at H0)
    happened = r["act_event"].dt.tz_convert("UTC").astype("datetime64[us, UTC]") <= r["_t"]
    r = r.loc[~happened].copy()
    off = off[~happened.to_numpy()]
    r["_t0"] = r["_t"] - pd.Timedelta(hours=24)
    r["horizon"] = horizon
    r["lead_h"] = off
    # last-7 medians per kind
    r["med7"], r["n_hist"] = np.nan, 0
    for kind in ("arr", "dep"):
        m = r["kind"] == kind
        if m.any():
            s = delay_series(se, kind)
            res = last_n_median(s, pd.DataFrame({"train_number": r.loc[m, "train_number"],
                                                 "station_code": r.loc[m, "station_code"], "t": r.loc[m, "_t"],
                                                 "run_start_date": r.loc[m, "start_date"]}))
            r.loc[m, "med7"], r.loc[m, "n_hist"] = res["med7"].to_numpy(), res["n_runs"].to_numpy()
    # corridor stress (arrivals of corridor trains at corridor stations)
    arr = delay_series(se[se["station_code"].isin(stations())], "arr")
    r["stress_station_24h"], r["stress_station_n"] = _stress(arr, r.rename(columns={}), ["station_code"])
    r["stress_corridor_24h"], r["stress_corridor_n"] = _stress(arr, r, None)
    ist = r["sched_event"]
    doy = ist.dt.dayofyear.to_numpy()
    r["doy_sin"], r["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    r["weekday"] = ist.dt.weekday
    r["tod_min"] = ist.dt.hour * 60 + ist.dt.minute
    r["cat_code"] = r["category"].map(lambda c: CAT_CODES[CAT_GROUP.get(c, "other")])
    r["cat_group"] = r["category"].map(lambda c: CAT_GROUP.get(c, "other"))
    r["kind_dep"] = (r["kind"] == "dep").astype(int)
    if horizon == "H0":
        reports = reports if reports is not None else simulate_reports(se, q_missing, seed)
        r = add_live(r, reports)
    return r


def assert_point_in_time(r: pd.DataFrame, se: pd.DataFrame) -> None:
    """Leakage check used by tests: nothing in r came from an event at/after t of its own run."""
    assert (r["_t"] < r["sched_event"].dt.tz_convert("UTC")).all()
    if "live_age_min" in r:
        assert (r["live_age_min"].dropna() > 0).all()
