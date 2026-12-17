"""Fog-risk proxy (V4 'Weather intelligence', V4.1 A10 G3 window).

Target per station-night N (20:00 IST on date N to 10:00 IST on N+1): minimum GHCNh
visibility < 1 km (night needs >= 6 visibility observations).
Inputs from archived forecasts at lead day 1 over the same window at the station's
forecast point: dewpoint_spread_min, rh_max, wind_min (km/h), low_cloud_max (%),
fog_code_any (WMO 45/48). This is a probability of observed fog, not a visibility forecast.
Train: nights 2024-12-01..2025-02-28. Check (G3): nights 2025-12-01..2026-01-15.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from .config import IST

FEATURES = ["dewpoint_spread_min", "rh_max", "wind_min", "low_cloud_max", "fog_code_any"]
GHCNH_TO_POINT = {"INI0000VIDP": "delhi", "INI0000VILK": "lucknow", "INI0000VEPT": "patna",
                  "INM00042474": "prayagraj", "INM00042483": "varanasi"}
TRAIN = (dt.date(2024, 12, 1), dt.date(2025, 2, 28))
CHECK = (dt.date(2025, 12, 1), dt.date(2026, 1, 15))
MIN_OBS = 6


def night_of(ts_ist: pd.Series) -> pd.Series:
    """Night label: 20:00-23:59 -> same date; 00:00-09:59 -> previous date; else NaT."""
    h = ts_ist.dt.hour
    d = ts_ist.dt.date
    prev = (ts_ist - pd.Timedelta(days=1)).dt.date
    out = pd.Series(pd.NaT, index=ts_ist.index, dtype="object")
    out[h >= 20] = d[h >= 20]
    out[h < 10] = prev[h < 10]
    return out


def night_targets(obs: pd.DataFrame) -> pd.DataFrame:
    o = obs[obs["ghcnh_id"].isin(GHCNH_TO_POINT) & obs["visibility_km"].notna()].copy()
    o["night"] = night_of(o["obs_time_ist"])
    o = o[o["night"].notna()]
    g = o.groupby(["ghcnh_id", "night"])["visibility_km"].agg(["min", "count"]).reset_index()
    g = g[g["count"] >= MIN_OBS]
    g["fog"] = (g["min"] < 1.0).astype(int)
    g["point_id"] = g["ghcnh_id"].map(GHCNH_TO_POINT)
    return g.rename(columns={"min": "vis_min_km", "count": "n_obs"})


def night_features(fc: pd.DataFrame, lead_day: int = 1) -> pd.DataFrame:
    """Aggregate hourly forecast rows (point_id, valid_time UTC, lead_day, ...) per point-night.
    Exposed for the backend: the same aggregation is used in serving."""
    f = fc[fc["lead_day"] == lead_day].copy()
    vt = pd.to_datetime(f["valid_time"])
    vt = vt.dt.tz_localize("UTC") if vt.dt.tz is None else vt
    f["night"] = night_of(vt.dt.tz_convert(IST))
    f = f[f["night"].notna()]
    f["spread"] = f["temp_c"] - f["dewpoint_c"]
    f["fogcode"] = f["weather_code"].isin([45, 48]).astype(int)
    g = f.groupby(["point_id", "night"]).agg(dewpoint_spread_min=("spread", "min"), rh_max=("rh", "max"),
                                             wind_min=("wind_kmh", "min"), low_cloud_max=("low_cloud_pct", "max"),
                                             fog_code_any=("fogcode", "max"), hours=("spread", "size")).reset_index()
    return g[g["hours"] >= 12].drop(columns=["hours"])


def climatology(train: pd.DataFrame) -> dict:
    """Fog frequency by (ghcnh_id, ISO week), smoothed over +-1 week, from training nights."""
    t = train.assign(week=pd.to_datetime(train["night"]).dt.isocalendar().week.astype(int))
    out = {}
    for s, g in t.groupby("ghcnh_id"):
        for w in range(1, 54):
            near = g[g["week"].isin([(w - 2) % 53 + 1, w, w % 53 + 1])]
            if len(near):
                out[(s, w)] = float(near["fog"].mean())
    out["_pooled"] = float(t["fog"].mean())
    return out


def clim_predict(clim: dict, df: pd.DataFrame) -> np.ndarray:
    w = pd.to_datetime(df["night"]).dt.isocalendar().week.astype(int)
    return np.array([clim.get((s, k), clim["_pooled"]) for s, k in zip(df["ghcnh_id"], w)])
