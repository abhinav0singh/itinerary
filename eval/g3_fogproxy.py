"""Fit the fog proxy and decide G3 (development data only).

G3 pass: on check nights (2025-12-01..2026-01-15), Brier skill over climatology > 0,
hit rate >= 0.6 and false-alarm ratio <= 0.5 at the threshold chosen on training nights
(max critical success index).
Writes models/fogproxy-v1.json, reports/g3_fogproxy.json, data/processed/fog_nights.parquet
Usage: python -m eval.g3_fogproxy
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from fare.config import PROCESSED, ROOT
from fare.fogproxy import CHECK, FEATURES as SPEC_FEATURES, TRAIN, climatology, clim_predict, night_features, night_targets
from fare.metrics import brier


def scores(p, y, thr):
    pred = p >= thr
    hits = int((pred & (y == 1)).sum())
    misses = int((~pred & (y == 1)).sum())
    fa = int((pred & (y == 0)).sum())
    return {"threshold": float(thr), "hits": hits, "misses": misses, "false_alarms": fa,
            "hit_rate": hits / max(hits + misses, 1), "far": fa / max(hits + fa, 1),
            "csi": hits / max(hits + misses + fa, 1)}


def main() -> None:
    import sys
    # E3: drop spec inputs the archive does not provide at lead day 1 (recorded, and G3 fails per spec)
    fc0 = pd.read_parquet(PROCESSED / "forecast_archive.parquet")
    col = {"low_cloud_max": "low_cloud_pct"}
    missing = [f for f, c in col.items() if fc0.loc[fc0["lead_day"] == 1, c].isna().all()]
    FEATURES = [f for f in SPEC_FEATURES if f not in missing]
    obs = pd.read_parquet(PROCESSED / "weather_obs.parquet")
    fc = pd.read_parquet(PROCESSED / "forecast_archive.parquet")
    tg = night_targets(obs)
    nf = night_features(fc, lead_day=1)
    df = tg.merge(nf, on=["point_id", "night"]).dropna(subset=FEATURES)
    df.to_parquet(PROCESSED / "fog_nights.parquet", index=False)
    tr = df[(df["night"] >= TRAIN[0]) & (df["night"] <= TRAIN[1])]
    ck = df[(df["night"] >= CHECK[0]) & (df["night"] <= CHECK[1])]
    X = tr[FEATURES].to_numpy(float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    lr = LogisticRegression(C=1.0, max_iter=1000).fit((X - mu) / sd, tr["fog"])
    coef = lr.coef_[0] / sd
    intercept = float(lr.intercept_[0] - (coef * mu).sum())

    def predict(d):
        z = intercept + d[FEATURES].to_numpy(float) @ coef
        return 1 / (1 + np.exp(-z))

    p_tr, p_ck = predict(tr), predict(ck)
    grid = np.round(np.arange(0.05, 0.96, 0.01), 2)
    best = max(grid, key=lambda t: scores(p_tr, tr["fog"].to_numpy(), t)["csi"])
    clim = climatology(tr)
    c_ck = clim_predict(clim, ck)
    y = ck["fog"].to_numpy()
    bs, bs_c = brier(p_ck, y), brier(c_ck, y)
    sc = scores(p_ck, y, best)
    res = {"train_nights": int(len(tr)), "train_fog_rate": float(tr["fog"].mean()),
           "check_nights": int(len(ck)), "check_fog_rate": float(y.mean()),
           "brier_proxy": bs, "brier_climatology": bs_c, "brier_skill": 1 - bs / bs_c,
           "train_scores_at_threshold": scores(p_tr, tr["fog"].to_numpy(), best), "check_scores": sc,
           "by_station_check": {s: {"n": int(len(g)), "fog_rate": float(g["fog"].mean()),
                                    "brier": brier(predict(g), g["fog"].to_numpy())} for s, g in ck.groupby("ghcnh_id")}}
    res["skill_rule_pass"] = bool(res["brier_skill"] > 0 and sc["hit_rate"] >= 0.6 and sc["far"] <= 0.5)
    res["E3_missing_inputs_at_lead1"] = missing
    res["features_used"] = FEATURES
    # Decision (project owner, 17 Dec 04:18 IST): accept the reduced-input proxy when only
    # inputs the archive does not provide are missing; the writeup states the omission.
    res["E3_deviation_accepted_by_owner"] = bool(missing)
    res["G3_pass"] = bool(res["skill_rule_pass"])
    res["G3_note"] = ("E3 failed: spec inputs missing from the archive at lead 1: " + ", ".join(missing)
                      + "; the project owner accepted the reduced-input proxy; G3 is judged on the skill rule.") if missing else ""
    res["rule"] = "Brier skill vs climatology > 0, hit rate >= 0.6, FAR <= 0.5 on 2025-12-01..2026-01-15 nights"
    model = {"features": FEATURES, "intercept": intercept, "coef": dict(zip(FEATURES, map(float, coef))), "threshold": float(best),
             "band_low_max": 0.2, "band_high_min": 0.5, "lead_day": 1, "window_ist": "20:00-10:00",
             "units": {"wind_min": "km/h", "low_cloud_max": "%", "rh_max": "%", "dewpoint_spread_min": "degC"},
             "G3": "pass" if res["G3_pass"] else "fail"}
    (ROOT / "models" / "fogproxy-v1.json").write_text(json.dumps(model, indent=2))
    (ROOT / "reports" / "g3_fogproxy.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "by_station_check"}, indent=1, default=str))


if __name__ == "__main__":
    main()
