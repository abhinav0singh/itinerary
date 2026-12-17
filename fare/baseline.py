"""Baseline engine (V4.1 A7 'Baseline engine'): last-7-run median delay + B1 slack logistic.

B1  : P(miss) = logistic(scheduled slack, leg-1 last-7 median arrival delay at S) [no live state]
B1L : same-day variant using leg 1's latest live reading (delay at an earlier stop and the
      scheduled time from that stop to S). Trained on development rows where the
      'live reading' is leg 1's recorded delay at an earlier stop; documented as B1L.
B0  : the pair's historical miss rate before t (Beta(1,4)-smoothed toward the pooled rate).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .history import delay_series, last_n_median

B1_FEATURES = ["sched_slack_run_min", "l1_med7"]  # spec-literal B1: slack + leg-1 recent delay
B1L_FEATURES = ["sched_slack_run_min", "live_delay", "hrs_to_change", "live_x_hrs", "l1_med7", "l2_med7"]
HORIZON_OFFSETS_H = {"H3": 96, "H1": 36, "H0": 6}


def leg2_kind(label_quality_run: pd.Series) -> pd.Series:
    return np.where(label_quality_run == "exact", "dep", "arr")


def add_med7(pdays: pd.DataFrame, se: pd.DataFrame, t: pd.Series) -> pd.DataFrame:
    """Attach l1_med7 (arrival at S) and l2_med7 (departure at S if exact, else arrival)."""
    out = pdays.copy()
    arr, dep = delay_series(se, "arr"), delay_series(se, "dep")
    q1 = pd.DataFrame({"train_number": out["leg1_train"], "station_code": out["station"], "t": t,
                       "run_start_date": out["l1_start_date"]})
    r1 = last_n_median(arr, q1)
    out["l1_med7"], out["l1_hist_runs"] = r1["med7"], r1["n_runs"]
    kind = leg2_kind(out["label_quality_run"])
    out["l2_med7"] = np.nan
    out["l2_hist_runs"] = 0
    for k, s in (("dep", dep), ("arr", arr)):
        m = kind == k
        if m.any():
            q2 = pd.DataFrame({"train_number": out.loc[m, "leg2_train"], "station_code": out.loc[m, "station"],
                               "t": t[m], "run_start_date": out.loc[m, "l2_start_date"]})
            r2 = last_n_median(s, q2)
            out.loc[m, "l2_med7"], out.loc[m, "l2_hist_runs"] = r2["med7"], r2["n_runs"]
    return out


def b0_rates(train_pdays: pd.DataFrame, prior_strength: float = 5.0) -> tuple[dict, float]:
    lab = train_pdays[train_pdays["missed"].notna()]
    pooled = float(lab["missed"].astype(float).mean())
    g = lab.groupby("pair_id")["missed"].agg(["sum", "count"])
    rates = ((g["sum"] + prior_strength * pooled) / (g["count"] + prior_strength)).to_dict()
    return rates, pooled


class Logistic:
    """Tiny standardised logistic regression (sklearn fit, coefficients exported)."""

    def __init__(self, features: list[str]):
        self.features = features
        self.mean_ = self.scale_ = self.coef_ = None
        self.intercept_ = 0.0

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "Logistic":
        from sklearn.linear_model import LogisticRegression
        A = X[self.features].to_numpy(float)
        self.mean_, self.scale_ = A.mean(0), A.std(0) + 1e-9
        lr = LogisticRegression(C=1.0, max_iter=1000).fit((A - self.mean_) / self.scale_, y)
        self.coef_, self.intercept_ = lr.coef_[0], float(lr.intercept_[0])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        A = X[self.features].to_numpy(float)
        z = ((A - self.mean_) / self.scale_) @ self.coef_ + self.intercept_
        return 1.0 / (1.0 + np.exp(-z))

    def raw(self) -> dict:
        """Coefficients in raw feature units: p = sigmoid(intercept + sum coef_i * x_i)."""
        c = self.coef_ / self.scale_
        return {"intercept": float(self.intercept_ - (c * self.mean_).sum()),
                "coef": dict(zip(self.features, map(float, c)))}

    def to_json(self) -> dict:
        return {"raw": self.raw(), "features": self.features, "mean": self.mean_.tolist(), "scale": self.scale_.tolist(),
                "coef": self.coef_.tolist(), "intercept": self.intercept_}

    @classmethod
    def from_json(cls, d: dict) -> "Logistic":
        m = cls(d["features"])
        m.mean_, m.scale_ = np.array(d["mean"]), np.array(d["scale"])
        m.coef_, m.intercept_ = np.array(d["coef"]), float(d["intercept"])
        return m


def live_rows(pdays: pd.DataFrame, se: pd.DataFrame, max_hrs: float = 12.0, per_pd: int = 4,
              seed: int = 0) -> pd.DataFrame:
    """B1L training rows: one row per (pair-day, earlier leg-1 stop with a recorded delay)
    within max_hrs scheduled time of S. Sub-sampled to per_pd rows per pair-day."""
    l1 = se[["source", "train_number", "start_date", "seq", "station_code", "sched_arr", "sched_dep",
             "act_arr", "act_dep", "arr_delay_min", "dep_delay_min"]]
    base = pdays[["pair_id", "service_date", "source", "leg1_train", "l1_start_date", "station", "l1_sched_arr"]]
    m = base.merge(l1, left_on=["source", "leg1_train", "l1_start_date"],
                   right_on=["source", "train_number", "start_date"])
    st_time = m["sched_dep"].fillna(m["sched_arr"])
    m["hrs_to_change"] = (m["l1_sched_arr"] - st_time).dt.total_seconds() / 3600
    m["live_delay"] = m["dep_delay_min"].astype(float).fillna(m["arr_delay_min"].astype(float))
    m["report_time"] = m[["act_arr", "act_dep"]].max(axis=1)
    m = m[(m["hrs_to_change"] > 0) & (m["hrs_to_change"] <= max_hrs) & m["live_delay"].notna()]
    rng = np.random.default_rng(seed)
    m = m.assign(_r=rng.random(len(m)))
    m = m[m.groupby(["pair_id", "service_date"])["_r"].rank(method="first") <= per_pd]
    m["live_x_hrs"] = m["live_delay"] * m["hrs_to_change"]
    return m[["pair_id", "service_date", "station_code", "hrs_to_change", "live_delay", "live_x_hrs", "report_time"]]


def residual_quantiles(df: pd.DataFrame, actual: str, pred: str, qs=(0.1, 0.5, 0.9)) -> dict:
    e = (df[actual].astype(float) - df[pred].astype(float)).dropna()
    return {f"q{int(q * 100)}": float(e.quantile(q)) for q in qs} | {"n": int(len(e))}
