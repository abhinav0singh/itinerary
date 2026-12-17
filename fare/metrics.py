"""Scoring helpers: Brier, ECE (10 equal-width bins), date-level bootstrap."""
from __future__ import annotations

import numpy as np
import pandas as pd


def brier(p, y) -> float:
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2))


def ece(p, y, bins: int = 10) -> float:
    p, y = np.asarray(p, float), np.asarray(y, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    tot = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            tot += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(tot)


def reliability(p, y, bins: int = 10) -> list[dict]:
    p, y = np.asarray(p, float), np.asarray(y, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return [{"bin": b, "n": int((idx == b).sum()), "p_mean": float(p[idx == b].mean()),
             "y_mean": float(y[idx == b].mean())} for b in range(bins) if (idx == b).any()]


def date_bootstrap_diff(df: pd.DataFrame, p_a: str, p_b: str, y: str, date_col: str,
                        reps: int = 2000, seed: int = 0) -> dict:
    """Brier(a) - Brier(b) with a 95% interval from resampling dates."""
    d = df[[p_a, p_b, y, date_col]].dropna()
    d = d.assign(la=(d[p_a] - d[y].astype(float)) ** 2, lb=(d[p_b] - d[y].astype(float)) ** 2)
    g = d.groupby(date_col).agg(la=("la", "sum"), lb=("lb", "sum"), n=("la", "size"))
    rng = np.random.default_rng(seed)
    k = len(g)
    A, B, N = g["la"].to_numpy(), g["lb"].to_numpy(), g["n"].to_numpy()
    idx = rng.integers(0, k, size=(reps, k))
    diffs = (A[idx].sum(1) - B[idx].sum(1)) / N[idx].sum(1)
    point = (A.sum() - B.sum()) / N.sum()
    return {"diff": float(point), "lo": float(np.quantile(diffs, 0.025)), "hi": float(np.quantile(diffs, 0.975)),
            "dates": int(k), "n": int(N.sum()), "reps": reps, "seed": seed}
