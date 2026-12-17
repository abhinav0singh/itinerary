"""Final test (16 Jan - 7 Feb 2026) and Dec 2026 holdout: run ONCE after eval-freeze.

Refuses to run unless the eval-freeze tag exists and every frozen file hash matches.
Scores FARE (frozen fare-v1, frozen calibration) and baselines B0/B1/B2 per horizon on exact
and approximate pairs, each also on the forward-only subset
(fare.population.pair_direction; the frozen population itself is unchanged); delay MAE and P10-P90 coverage. Writes reports/final_test.json.
Usage: python -m eval.final_test [--window test|holdout_2026]
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import numpy as np
import pandas as pd

from eval.fare_dev import MODEL, pool_rows, predict_pairdays
from eval.freeze import verify
from fare.baseline import Logistic, b0_rates
from fare.calibrate import Calibrator
from fare.config import PROCESSED, ROOT, window
from fare.features import target_rows
from fare.guard import require_freeze
from fare.metrics import brier, date_bootstrap_diff, ece, reliability
from fare.pairs import build_pair_days
from fare.population import pair_direction
from fare.residuals import ResidualPool
from fare.train import SEED

TEST_SEED = SEED + 1000


def score(g: pd.DataFrame) -> dict:
    y = g["missed"].astype(float).to_numpy()
    r = {"n": int(len(g)), "events": int(y.sum()), "dates": int(g["service_date"].nunique()),
         "brier": {c: brier(g[c], y) for c in ("p_cal", "p_b0", "p_b1", "p_b2")},
         "ece": {c: ece(g[c], y) for c in ("p_cal", "p_b0", "p_b1")},
         "reliability_cal": reliability(g["p_cal"], y)}
    for b in ("p_b0", "p_b1", "p_b2"):
        r[f"vs_{b}"] = date_bootstrap_diff(g, "p_cal", b, "missed", "service_date", seed=TEST_SEED)
    return r


def main() -> None:
    require_freeze()
    bad = verify()
    if bad:
        raise SystemExit(f"frozen files changed since eval-freeze: {bad}")
    win = sys.argv[sys.argv.index("--window") + 1] if "--window" in sys.argv else "test"
    src = "kaggle" if win == "test" else "ntes"
    lo, hi = window(win)
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    pop = pd.read_parquet(ROOT / "eval" / "population.parquet")
    dmap = dict(zip(pop["pair_id"], pair_direction(pop)))
    pdays = build_pair_days(pop, se, include_protected_outcomes=True)
    pdays = pdays[(pdays["source"] == src) & pdays["labelled"]].copy()
    pdays["missed"] = pdays["missed"].astype(bool)
    dev = pdays[(pdays["service_date"] <= dt.date(2025, 12, 31))]
    test = pdays[(pdays["service_date"] >= lo) & (pdays["service_date"] <= hi)].reset_index(drop=True)
    if src == "ntes":
        dk = build_pair_days(pop, se)
        dev = dk[(dk["source"] == "kaggle") & dk["labelled"] & ~dk["protected"] & (dk["service_date"] <= dt.date(2025, 12, 31))]
        dev = dev.assign(missed=dev["missed"].astype(bool))
    rates, pooled = b0_rates(dev)
    b1 = Logistic.from_json(json.loads((ROOT / "models" / "baseline-v1" / "b1.json").read_text()))
    q = json.loads((ROOT / "eval" / "feed_q.json").read_text())["pooled"]["q"]
    meta = json.loads((MODEL / "pool_meta.json").read_text())
    pool = ResidualPool(pd.read_parquet(MODEL / "residual_pool.parquet"), meta["stress_edges"])
    variants = json.loads((MODEL / "variants.json").read_text())
    rows = target_rows(se, source=src)
    rng = np.random.default_rng(TEST_SEED)
    out = {"window": win, "dates": [str(lo), str(hi)], "seed": TEST_SEED, "model_version": "fare-v1",
           "frozen_files_verified": True, "horizons": {}}
    for i, h in enumerate(("H3", "H1", "H0")):
        ev, ok = predict_pairdays(test, se, rows, h, i, rng, q, pool, meta["stress_edges"], meta.get("paired", True),
                                  rates, pooled, b1, variants)
        cal = Calibrator.from_json(json.loads((MODEL / f"calibration_{h}.json").read_text()))
        ev["p_cal"] = cal(ev["p_raw"].to_numpy())
        hx = {"pair_days_scored": int(len(ev)), "pair_days_without_leg_rows": int((~ok).sum())}
        ev["direction"] = ev["pair_id"].map(dmap)
        for lq in ("exact", "approximate"):
            for sub, g in ((lq, ev[ev["label_quality_run"] == lq]),
                           (f"{lq}_forward", ev[(ev["label_quality_run"] == lq) & (ev["direction"] == "forward")])):
                if len(g):
                    hx[sub] = score(g)
        out["horizons"][h] = hx
        print(h, json.dumps({lq: hx[lq]["brier"] for lq in ("exact",) if lq in hx}))
    (ROOT / "reports" / f"final_{win}.json").write_text(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
