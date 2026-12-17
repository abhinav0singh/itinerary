"""Residual pool and paired simulation (V4 model spec 2-4).

Pool: out-of-fold residuals e = d - d_hat from the two December folds.
Bucket b = (horizon, category group, stress band, distance band); each bucket needs
MIN_BUCKET residuals, otherwise it merges by dropping distance band, then stress band,
then category. Without a passing fog proxy (G3), the conditioning band is the observed
corridor stress band (mean corridor delay over the previous 24 h, visible before t),
documented as a substitute for the fog-risk band.

Paired simulation: for a journey, draw a donor date D' with the journey's band; draw both
legs' residuals from D' (fallback: the leg's bucket across all dates of that band).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_BUCKET = 200
N_DRAWS = 2000
DIST_EDGES = [360.0, 840.0]   # scheduled minutes from origin


def dist_band(x) -> np.ndarray:
    return np.digitize(np.asarray(x, float), DIST_EDGES)


def stress_edges(pool_stress: pd.Series) -> list[float]:
    s = pool_stress.dropna()
    return [float(s.quantile(1 / 3)), float(s.quantile(2 / 3))]


def stress_band(x, edges) -> np.ndarray:
    v = np.asarray(x, float)
    b = np.digitize(np.nan_to_num(v, nan=edges[0] - 1), edges)  # missing stress -> low band
    return b


class ResidualPool:
    def __init__(self, rows: pd.DataFrame, edges: list[float]):
        """rows: horizon, cat_group, stress_corridor_24h, sched_min_from_origin, event_date, resid."""
        r = rows.copy()
        r["sb"] = stress_band(r["stress_corridor_24h"], edges)
        r["db"] = dist_band(r["sched_min_from_origin"])
        self.edges = edges
        self.rows = r
        self.levels = [("horizon", "cat_group", "sb", "db"), ("horizon", "cat_group", "sb"),
                       ("horizon", "cat_group"), ("horizon",)]
        self.by_date = {lv: {tuple(k): g["resid"].to_numpy() for k, g in r.groupby(list(lv) + ["event_date"])}
                        for lv in self.levels}
        self.by_bucket = {lv: {tuple(k): g["resid"].to_numpy() for k, g in r.groupby(list(lv))}
                          for lv in self.levels}
        self.counts = {lv: {k: len(v) for k, v in self.by_bucket[lv].items()} for lv in self.levels}
        day = r.groupby("event_date")["stress_corridor_24h"].median()
        self.date_band = pd.Series(stress_band(day.values, edges), index=day.index)

    def bucket(self, horizon, cat_group, sb, db):
        full = (horizon, cat_group, sb, db)
        for lv in self.levels:
            key = tuple(full[i] for i, name in enumerate(("horizon", "cat_group", "sb", "db")) if name in lv)
            if self.counts[lv].get(key, 0) >= MIN_BUCKET:
                return lv, key
        return self.levels[-1], (horizon,)

    def quantiles(self, horizon, cat_group, sb, db, qs=(0.1, 0.5, 0.9)) -> list[float]:
        lv, key = self.bucket(horizon, cat_group, sb, db)
        return [float(np.quantile(self.by_bucket[lv][key], q)) for q in qs]

    def draw_pair(self, rng, horizon, band, legs: list[tuple], n=N_DRAWS, paired=True) -> np.ndarray:
        """legs: [(cat_group, sb, db), ...]; returns residual draws, shape (n, len(legs))."""
        dates = self.date_band.index[self.date_band.values == band]
        if len(dates) == 0:
            dates = self.date_band.index
        donors = rng.choice(np.asarray(dates), size=n)
        out = np.empty((n, len(legs)))
        for j, (cg, sb, db) in enumerate(legs):
            lv, key = self.bucket(horizon, cg, sb, db)
            allv = self.by_bucket[lv][key]
            if not paired:
                out[:, j] = rng.choice(allv, size=n)
                continue
            for d in np.unique(donors):
                m = donors == d
                arr = self.by_date[lv].get(key + (d,))
                src = arr if arr is not None and len(arr) else allv
                out[m, j] = rng.choice(src, size=int(m.sum()))
        return out


def miss_probability(d1_hat, d2_hat, slack_min, e: np.ndarray, mct: float = 30.0) -> float:
    """A1 = S1 + d1 + e1;  T2 = S2 + max(0, d2 + e2);  miss iff A1 + m > T2."""
    a1 = d1_hat + e[:, 0]
    t2 = slack_min + np.maximum(0.0, d2_hat + e[:, 1])
    return float(np.mean(a1 + mct > t2))
