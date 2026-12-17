"""Calibration: none vs Platt vs isotonic by 5-fold CV over dates (V4 spec 6, A10 G5).
Isotonic only with >= 200 miss events. Chosen by lowest log-loss."""
from __future__ import annotations

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

EPS = 1e-4
ISOTONIC_MIN_EVENTS = 200


def _logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def logloss(p, y) -> float:
    p = np.clip(p, EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


class Calibrator:
    def __init__(self, method: str):
        self.method = method
        self.a = self.b = None
        self.iso = None

    def fit(self, p, y):
        if self.method == "platt":
            lr = LogisticRegression(C=1e6, max_iter=1000).fit(_logit(p).reshape(-1, 1), y)
            self.a, self.b = float(lr.coef_[0][0]), float(lr.intercept_[0])
        elif self.method == "isotonic":
            self.iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(p, y)
        return self

    def __call__(self, p):
        p = np.asarray(p, float)
        if self.method == "none":
            return p
        if self.method == "platt":
            return 1 / (1 + np.exp(-(self.a * _logit(p) + self.b)))
        return self.iso.predict(p)

    def to_json(self) -> dict:
        d = {"method": self.method}
        if self.method == "platt":
            d |= {"a": self.a, "b": self.b}
        if self.method == "isotonic":
            d |= {"x": self.iso.X_thresholds_.tolist(), "y": self.iso.y_thresholds_.tolist()}
        return d

    @classmethod
    def from_json(cls, d):
        c = cls(d["method"])
        if c.method == "platt":
            c.a, c.b = d["a"], d["b"]
        if c.method == "isotonic":
            c.iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip")
            c.iso.fit(np.array(d["x"]), np.array(d["y"]))
        return c


def cross_fit(p, y, dates, method: str, k: int = 5, seed: int = 0) -> np.ndarray:
    """Out-of-fold calibrated predictions; folds are groups of dates."""
    p, y, dates = np.asarray(p, float), np.asarray(y, float), np.asarray(dates)
    ud = np.unique(dates)
    rng = np.random.default_rng(seed)
    fold_of = dict(zip(ud, rng.permutation(len(ud)) % k))
    f = np.array([fold_of[d] for d in dates])
    out = np.empty_like(p)
    for i in range(k):
        te = f == i
        out[te] = Calibrator(method).fit(p[~te], y[~te])(p[te])
    return out


def choose(p, y, dates, seed: int = 0) -> tuple[str, dict]:
    methods = ["none", "platt"] + (["isotonic"] if np.sum(y) >= ISOTONIC_MIN_EVENTS else [])
    scores = {m: logloss(cross_fit(p, y, dates, m, seed=seed), y) for m in methods}
    return min(scores, key=scores.get), scores
