"""Delay model per horizon (V4 model spec 1-2) with dev-only variant selection.

Variants per horizon (all predict base + deviation; base = live delay (H0, if any) else
last-7 median else station stress else 0, because trees cannot extrapolate fog-season levels):
  lgb_l1         : LightGBM, L1 loss (spec default)
  lgb_huber_w3   : LightGBM, Huber loss, winter months (Dec-Feb) weighted x3
  med7           : no tree model, prediction = base
Selection: lowest mean MAE over the two December residual folds (development data only).

Folds (by run start_date; protected windows never used):
  fold_dec1 : fit <= 2025-11-30, predict 2025-12-01..12-15   (residual pool)
  fold_dec2 : fit <= 2025-12-15, predict 2025-12-16..12-31   (residual pool)
  cal       : fit <= 2025-12-31, predict 2026-01-01..01-15   (calibration, G4/G5); shipped model
"""
from __future__ import annotations

import datetime as dt
import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from .config import PROCESSED, ROOT
from .features import FEATURES, LIVE_FEATURES, build, target_rows
from .guard import protected

VERSION = "fare-v1"
SEED = 20261218
FOLDS = {
    "fold_dec1": (dt.date(2025, 11, 30), dt.date(2025, 12, 1), dt.date(2025, 12, 15)),
    "fold_dec2": (dt.date(2025, 12, 15), dt.date(2025, 12, 16), dt.date(2025, 12, 31)),
    "cal": (dt.date(2025, 12, 31), dt.date(2026, 1, 1), dt.date(2026, 1, 15)),
}
PARAMS = dict(objective="l1", learning_rate=0.05, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.9,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=SEED, num_threads=4)
VARIANTS = {"lgb_l1": dict(params=PARAMS, rounds=600, winter_w=1.0),
            "lgb_huber_w3": dict(params=dict(PARAMS, objective="huber"), rounds=300, winter_w=3.0),
            "med7": None}


def features_for(h: str) -> list[str]:
    return FEATURES + (LIVE_FEATURES if h == "H0" else []) + ["base"]


def base_of(X: pd.DataFrame, h: str) -> pd.Series:
    b = X["med7"].copy()
    if h == "H0" and "live_delay" in X:
        b = X["live_delay"].where(X["has_live"] == 1, b)
    return b.fillna(X["stress_station_24h"]).fillna(0.0)


def fit(train: pd.DataFrame, h: str, variant: str) -> lgb.Booster | None:
    v = VARIANTS[variant]
    if v is None:
        return None
    m = pd.to_datetime(train["start_date"]).dt.month
    w = np.where(m.isin([12, 1, 2]), v["winter_w"], 1.0)
    ds = lgb.Dataset(train[features_for(h)], label=train["delay"] - train["base"], weight=w)
    return lgb.train(v["params"], ds, num_boost_round=v["rounds"])


def predict(bst: lgb.Booster | None, X: pd.DataFrame, h: str) -> np.ndarray:
    if bst is None:
        return X["base"].to_numpy(float)
    return X["base"].to_numpy(float) + bst.predict(X[features_for(h)])


def main() -> None:
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    q = json.loads((ROOT / "eval" / "feed_q.json").read_text())["pooled"]["q"]
    rows = target_rows(se)
    rows = rows[~rows["start_date"].map(protected) & (rows["start_date"] <= dt.date(2026, 1, 15))]
    out = ROOT / "models" / VERSION
    out.mkdir(parents=True, exist_ok=True)
    report = {"version": VERSION, "seed": SEED, "q_missing": q, "horizons": {}}
    for i, h in enumerate(("H3", "H1", "H0")):
        X = build(se, rows, h, seed=SEED + i, q_missing=q)
        X["base"] = base_of(X, h)
        X["fold"] = None
        rep: dict = {"variants": {}}
        models = {}
        for v in VARIANTS:
            X[f"pred_{v}"] = np.nan
            rep["variants"][v] = {}
            for name, (fit_end, lo, hi) in FOLDS.items():
                te = (X["start_date"] >= lo) & (X["start_date"] <= hi)
                bst = fit(X[X["start_date"] <= fit_end], h, v)
                X.loc[te, f"pred_{v}"] = predict(bst, X.loc[te], h)
                X.loc[te, "fold"] = name
                ev = X.loc[te]
                rep["variants"][v][name] = {"n": int(te.sum()),
                                            "mae": float((ev["delay"] - ev[f"pred_{v}"]).abs().mean()),
                                            "bias": float((ev["delay"] - ev[f"pred_{v}"]).mean())}
                if name == "cal":
                    models[v] = bst
        sel = min(VARIANTS, key=lambda v: np.mean([rep["variants"][v][f]["mae"] for f in ("fold_dec1", "fold_dec2")]))
        rep["selected"] = sel
        rep["selection_rule"] = "lowest mean MAE over fold_dec1 and fold_dec2 (development)"
        X["pred"] = X[f"pred_{sel}"]
        if models[sel] is not None:
            models[sel].save_model(str(out / f"lgb_{h}.txt"))
            rep["importance_gain"] = dict(zip(models[sel].feature_name(),
                                              map(float, models[sel].feature_importance("gain"))))
        if h == "H0":
            for name in FOLDS:
                ev = X[(X["fold"] == name) & (X["has_live"] == 1)]
                rep.setdefault("persistence_live_rows", {})[name] = {
                    "mae_persistence": float((ev["delay"] - ev["live_delay"]).abs().mean()),
                    "mae_selected": float((ev["delay"] - ev["pred"]).abs().mean())}
        report["horizons"][h] = rep
        X.drop(columns=["_t0"]).to_parquet(PROCESSED / f"fare_rows_{h}.parquet", index=False)
        print(h, "selected", sel, json.dumps(rep["variants"], indent=None)[:900])
    (ROOT / "reports" / "fare_delay_dev.json").write_text(json.dumps(report, indent=2))
    (out / "variants.json").write_text(json.dumps({h: r["selected"] for h, r in report["horizons"].items()}, indent=2))


if __name__ == "__main__":
    main()
