"""Population direction split (forward vs backtrack) and FARE gates per subset, development only.

The frozen population is not changed. Pairs are annotated with fare.population.pair_direction
and the calibration-window evaluation of eval.fare_dev is repeated (same seed, same frozen
models, cross-fitted calibration on exact pairs) for: all pairs, forward-only, backtrack-only.
Never reads protected outcomes. Writes reports/population_direction.json.
Usage: python -m eval.direction_dev
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from eval.fare_dev import MODEL, predict_pairdays
from fare.baseline import Logistic, b0_rates
from fare.calibrate import choose, cross_fit
from fare.config import PROCESSED, ROOT, window
from fare.features import target_rows
from fare.metrics import brier, date_bootstrap_diff, ece
from fare.population import pair_direction
from fare.residuals import ResidualPool
from fare.train import SEED
import datetime as dt


def gate_metrics(g: pd.DataFrame) -> dict:
    y = g["missed"].astype(float).to_numpy()
    method, _ = choose(g["p_raw"].to_numpy(), y, g["service_date"].to_numpy(), seed=SEED)
    g = g.assign(p_cal=cross_fit(g["p_raw"], y, g["service_date"], method, seed=SEED))
    res = {"n": int(len(g)), "events": int(y.sum()), "pairs": int(g["pair_id"].nunique()),
           "dates": int(g["service_date"].nunique()), "calibration": method,
           "brier": {c: brier(g[c], y) for c in ("p_cal", "p_b0", "p_b1", "p_b2")},
           "ece_cal": ece(g["p_cal"], y)}
    best = min(("p_b0", "p_b1", "p_b2"), key=lambda c: res["brier"][c])
    res["best_baseline"] = best
    res["vs_best_baseline"] = date_bootstrap_diff(g, "p_cal", best, "missed", "service_date", seed=SEED)
    res["vs_b0"] = date_bootstrap_diff(g, "p_cal", "p_b0", "missed", "service_date", seed=SEED)
    g4 = res["vs_best_baseline"]["hi"] < 0
    g5 = res["ece_cal"] <= 0.05 and res["vs_b0"]["hi"] < 0 and res["events"] >= 25
    res["gates"] = {"G4": "pass" if g4 else "fail", "G5": "pass" if g5 else "fail",
                    "evidence_level": "probability" if (g4 and g5) else ("band" if res["vs_b0"]["hi"] < 0 else "facts")}
    return res


def main() -> None:
    pop = pd.read_parquet(ROOT / "eval" / "population.parquet")
    pop["direction"] = pair_direction(pop)
    out = {"seed": SEED, "population_counts": {
        lq: {d: int(n) for d, n in g["direction"].value_counts().items()} for lq, g in pop.groupby("label_quality")}}
    dmap = dict(zip(pop["pair_id"], pop["direction"]))

    rng = np.random.default_rng(SEED)
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    q = json.loads((ROOT / "eval" / "feed_q.json").read_text())["pooled"]["q"]
    variants = json.loads((MODEL / "variants.json").read_text())
    meta = json.loads((MODEL / "pool_meta.json").read_text())
    pool = ResidualPool(pd.read_parquet(MODEL / "residual_pool.parquet"), meta["stress_edges"])
    pdays = pd.read_parquet(PROCESSED / "pair_days.parquet")
    pdays = pdays[(pdays["source"] == "kaggle") & ~pdays["protected"] & pdays["labelled"]].copy()
    pdays["missed"] = pdays["missed"].astype(bool)
    rates, pooled = b0_rates(pdays[pdays["service_date"] <= dt.date(2025, 12, 31)])
    b1 = Logistic.from_json(json.loads((ROOT / "models" / "baseline-v1" / "b1.json").read_text()))
    lo, hi = window("calibration")
    cal = pdays[(pdays["service_date"] >= lo) & (pdays["service_date"] <= hi)].reset_index(drop=True)
    rows = target_rows(se)
    out["horizons"] = {}
    for i, h in enumerate(("H3", "H1", "H0")):
        ev, _ = predict_pairdays(cal, se, rows, h, i, rng, q, pool, meta["stress_edges"], meta.get("paired", True),
                                 rates, pooled, b1, variants)
        ev = ev[ev["label_quality_run"] == "exact"].copy()
        ev["direction"] = ev["pair_id"].map(dmap)
        out["horizons"][h] = {"all": gate_metrics(ev)}
        for d in ("forward", "backtrack"):
            g = ev[ev["direction"] == d]
            out["horizons"][h][d] = gate_metrics(g) if len(g) and g["missed"].sum() else {"n": int(len(g))}
        print(h, {k: (v.get("gates"), v.get("n"), v.get("events")) for k, v in out["horizons"][h].items()})
    (ROOT / "reports" / "population_direction.json").write_text(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
