"""Ablation: horizon models with and without fog-proxy features (development folds only).

Uses the selected variant per horizon, refits on the December folds with weather features
added, and compares MAE overall and on fog nights (corridor proxy score >= threshold).
Writes reports/weather_ablation.json. Usage: python -m eval.weather_ablation
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from fare.config import PROCESSED, ROOT
from fare.train import FOLDS, VARIANTS, features_for
from fare.weather_features import add_weather, score_table
import fare.train as T


def main() -> None:
    model = json.loads((ROOT / "models" / "fogproxy-v1.json").read_text())
    fc = pd.read_parquet(PROCESSED / "forecast_archive.parquet")
    scores = score_table(fc, model)
    variants = json.loads((ROOT / "models" / "fare-v1" / "variants.json").read_text())
    out = {"threshold": model["threshold"], "horizons": {}}
    for h in ("H1", "H0"):
        X = add_weather(pd.read_parquet(PROCESSED / f"fare_rows_{h}.parquet"), scores, h)
        v = variants[h]
        if VARIANTS[v] is None:
            v = "lgb_l1"
        res = {}
        for name in ("fold_dec1", "fold_dec2"):
            fit_end, lo, hi = FOLDS[name]
            tr = X[X["start_date"] <= fit_end]
            te = X[(X["start_date"] >= lo) & (X["start_date"] <= hi)]
            fog = te["fog_corridor"] >= model["threshold"]
            r = {}
            for label, extra in (("no_weather", []), ("weather", ["fog_station", "fog_corridor"])):
                orig = T.features_for
                T.features_for = lambda hh, e=extra: orig(hh) + e
                try:
                    bst = T.fit(tr, h, v)
                    p = T.predict(bst, te, h)
                finally:
                    T.features_for = orig
                err = (te["delay"] - p).abs()
                r[label] = {"mae": float(err.mean()), "mae_fog_nights": float(err[fog].mean()), "n_fog": int(fog.sum())}
            res[name] = r
        mean = lambda k, key: float(np.mean([res[f][k][key] for f in res]))  # noqa: E731
        res["summary"] = {k: {"mae": mean(k, "mae"), "mae_fog_nights": mean(k, "mae_fog_nights")}
                          for k in ("no_weather", "weather")}
        res["weather_helps"] = bool(res["summary"]["weather"]["mae_fog_nights"] < res["summary"]["no_weather"]["mae_fog_nights"]
                                    and res["summary"]["weather"]["mae"] <= res["summary"]["no_weather"]["mae"])
        res["variant"] = v
        out["horizons"][h] = res
        print(h, json.dumps(res["summary"]), "helps:", res["weather_helps"])
    (ROOT / "reports" / "weather_ablation.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
