"""Train and evaluate the baseline engine on development data only.

Fit window: leg-2 start_date 2025-02-08 .. 2025-12-31.  Evaluation: calibration window
2026-01-01 .. 2026-01-15 (development). Never reads protected outcomes.

Writes models/baseline-v1/{b1.json,b1l.json,ranges.json,b0.json,manifest.json}
and reports/baseline_dev_eval.json.
Usage: python -m fare.train_baseline
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess

import numpy as np
import pandas as pd

from .baseline import (B1_FEATURES, B1L_FEATURES, HORIZON_OFFSETS_H, Logistic, add_med7, b0_rates,
                       live_rows, residual_quantiles)
from .config import PROCESSED, ROOT, window
from .metrics import brier, date_bootstrap_diff, ece, reliability

VERSION = "baseline-v1"
SEED = 20261217
FIT_END = dt.date(2025, 12, 31)


def _sha(p) -> str:
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def load():
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    pdays = pd.read_parquet(PROCESSED / "pair_days.parquet")
    pdays = pdays[(pdays["source"] == "kaggle") & ~pdays["protected"] & pdays["labelled"]].copy()
    assert pdays["missed"].notna().all()
    pdays["missed"] = pdays["missed"].astype(bool)
    for c in ("l1_arr_delay_min", "l2_dep_delay_min", "l2_arr_delay_min"):
        pdays[c] = pd.to_numeric(pdays[c], errors="coerce")
    pdays["l2_event_delay"] = np.where(pdays["label_quality_run"] == "exact",
                                       pdays["l2_dep_delay_min"], pdays["l2_arr_delay_min"])
    return se, pdays


def with_features(pdays, se, horizon):
    t = pdays["l2_sched_dep"] - pd.Timedelta(hours=HORIZON_OFFSETS_H[horizon])
    x = add_med7(pdays, se, t)
    x["t"] = t
    return x


def evaluate(df, p_col, label):
    out = {}
    for lq, g in [("exact", df[df["label_quality_run"] == "exact"]),
                  ("approximate", df[df["label_quality_run"] == "approximate"])]:
        if len(g) == 0:
            continue
        y = g["missed"].astype(float)
        bs, bs0 = brier(g[p_col], y), brier(g["p_b0"], y)
        out[lq] = {"n": int(len(g)), "events": int(y.sum()), "dates": int(g["service_date"].nunique()),
                   "brier": bs, "brier_b0": bs0, "brier_skill_vs_b0": 1 - bs / bs0 if bs0 > 0 else None,
                   "ece": ece(g[p_col], y), "reliability": reliability(g[p_col], y),
                   "vs_b0": date_bootstrap_diff(g, p_col, "p_b0", "missed", "service_date", seed=SEED)}
    return out


def evidence_level(ex: dict) -> str:
    """A10 G5 rule on exact pairs (and A2: approximate gets band at most)."""
    beats_b0 = ex["vs_b0"]["hi"] < 0
    if ex["ece"] <= 0.05 and beats_b0 and ex["events"] >= 25:
        return "probability"
    if beats_b0:
        return "band"
    return "facts"


def main() -> None:
    se, pdays = load()
    fit_lo, _ = window("training")
    cal_lo, cal_hi = window("calibration")
    fit = pdays[(pdays["service_date"] >= fit_lo) & (pdays["service_date"] <= FIT_END)]
    cal = pdays[(pdays["service_date"] >= cal_lo) & (pdays["service_date"] <= cal_hi)]
    rates, pooled = b0_rates(fit)

    report = {"version": VERSION, "seed": SEED, "fit_window": [str(fit_lo), str(FIT_END)],
              "eval_window": [str(cal_lo), str(cal_hi)], "horizons": {}}
    models = {}
    # --- B1 at H1 timing (used for H3/H1/H0-without-live) ---
    fx = with_features(fit, se, "H1").dropna(subset=B1_FEATURES)
    b1 = Logistic(B1_FEATURES).fit(fx, fx["missed"].to_numpy())
    models["b1"] = b1
    report["fit_rows_b1"] = int(len(fx))
    ranges = {"l1_arr": residual_quantiles(fx, "l1_arr_delay_min", "l1_med7")}
    for lq in ("exact", "approximate"):
        g = fx[fx["label_quality_run"] == lq]
        ranges[f"l2_{lq}"] = residual_quantiles(g, "l2_event_delay", "l2_med7")

    for h in ("H3", "H1", "H0"):
        cx = with_features(cal, se, h)
        cx["p_b0"] = cx["pair_id"].map(rates).fillna(pooled)
        ok = cx.dropna(subset=B1_FEATURES).copy()
        ok["p_b1"] = b1.predict(ok)
        res = {"coverage_rows_with_history": float(len(ok) / len(cx)), "b1": evaluate(ok, "p_b1", "b1")}
        # delay baseline: MAE of last-7 median and P10-P90 coverage
        e1 = (ok["l1_arr_delay_min"] - ok["l1_med7"]).abs()
        lo = ok["l1_med7"] + ranges["l1_arr"]["q10"]
        hi = ok["l1_med7"] + ranges["l1_arr"]["q90"]
        res["delay_l1"] = {"mae_med7": float(e1.mean()),
                           "p10_p90_coverage": float(ok["l1_arr_delay_min"].between(lo, hi).mean())}
        report["horizons"][h] = res

    # --- B1L: same-day with live leg-1 reading ---
    fx0 = with_features(fit, se, "H0")
    lr = live_rows(fx0, se, seed=SEED)
    f0 = lr.merge(fx0, on=["pair_id", "service_date"]).dropna(subset=B1L_FEATURES)
    f0 = f0[f0["report_time"] < f0["l1_sched_arr"]]  # reading must precede S (no leakage)
    b1l = Logistic(B1L_FEATURES).fit(f0, f0["missed"].to_numpy())
    models["b1l"] = b1l
    report["fit_rows_b1l"] = int(len(f0))
    cx0 = with_features(cal, se, "H0")
    cl = live_rows(cx0, se, seed=SEED).merge(cx0, on=["pair_id", "service_date"]).dropna(subset=B1L_FEATURES)
    cl["p_b0"] = cl["pair_id"].map(rates).fillna(pooled)
    cl["p_b1l"] = b1l.predict(cl)
    report["horizons"]["H0_live"] = {"b1l": evaluate(cl, "p_b1l", "b1l"),
                                     "note": "one row per (pair-day, earlier leg-1 stop) within 12 h of S"}

    levels = {}
    for h, key, m in (("H3", "b1", "b1"), ("H1", "b1", "b1"), ("H0", "b1", "b1"), ("H0_live", "b1l", "b1l")):
        ex = report["horizons"][h][key].get("exact")
        levels[h] = evidence_level(ex) if ex else "facts"
    report["evidence_levels_exact"] = levels
    report["evidence_rule"] = ("probability iff exact-pair ECE<=0.05, Brier diff vs B0 95% CI below zero, "
                               ">=25 exact misses; band iff CI below zero; else facts. Approximate pairs: band at most.")

    out = ROOT / "models" / VERSION
    out.mkdir(parents=True, exist_ok=True)
    (out / "b1.json").write_text(json.dumps(b1.to_json(), indent=2))
    (out / "b1l.json").write_text(json.dumps(b1l.to_json(), indent=2))
    (out / "ranges.json").write_text(json.dumps(ranges, indent=2))
    (out / "b0.json").write_text(json.dumps({"pooled": pooled, "rates": rates}, indent=2))
    (out / "evidence.json").write_text(json.dumps(levels, indent=2))
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = ""
    manifest = {"model_version": VERSION, "kind": "baseline", "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "git_commit": commit or None, "seed": SEED,
                "data_hash": {"pair_days": _sha(PROCESSED / "pair_days.parquet"),
                              "stop_events": _sha(PROCESSED / "stop_events.parquet"),
                              "population": _sha(ROOT / "eval" / "population.parquet")},
                "files": {f.name: _sha(f) for f in sorted(out.glob("*.json")) if f.name != "manifest.json"},
                "evidence_levels": levels, "calibration_method": "none (logistic)",
                "metrics_report": "reports/baseline_dev_eval.json"}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (ROOT / "reports" / "baseline_dev_eval.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps({k: report[k] for k in ("fit_rows_b1", "fit_rows_b1l", "evidence_levels_exact")}, indent=2))
    for h, r in report["horizons"].items():
        for key in ("b1", "b1l"):
            if key in r:
                for lq, v in r[key].items():
                    print(h, key, lq, {k: (round(v[k], 4) if isinstance(v[k], float) else v[k])
                                       for k in ("n", "events", "brier", "brier_b0", "ece")}, v["vs_b0"])
        if "delay_l1" in r:
            print(h, "delay_l1", r["delay_l1"], "coverage", r["coverage_rows_with_history"])


if __name__ == "__main__":
    main()
