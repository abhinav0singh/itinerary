"""FARE on development data: residual pool, E6, paired simulation on the calibration window,
calibration choice (G5) and FARE vs baselines (G4). Never reads protected outcomes.

Writes models/fare-v1/{residual_pool.parquet, pool_meta.json, calibration_<H>.json, gates.json}
and reports/fare_dev_gates.json.
Usage: python -m eval.fare_dev
"""
from __future__ import annotations

import datetime as dt
import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from fare.baseline import Logistic, b0_rates
from fare.calibrate import Calibrator, choose, cross_fit, logloss
from fare.config import IST, PROCESSED, ROOT, window
from fare.features import build, target_rows
from fare.metrics import brier, date_bootstrap_diff, ece, reliability
from fare.residuals import N_DRAWS, ResidualPool, dist_band, miss_probability, stress_band, stress_edges
from fare.train import SEED, VERSION, base_of, predict

OFFSET_H = {"H3": 96.0, "H1": 36.0}
MODEL = ROOT / "models" / VERSION


def pool_rows() -> pd.DataFrame:
    parts = []
    for h in ("H3", "H1", "H0"):
        X = pd.read_parquet(PROCESSED / f"fare_rows_{h}.parquet")
        X = X[X["fold"].isin(["fold_dec1", "fold_dec2"])]
        parts.append(pd.DataFrame({
            "horizon": h, "cat_group": X["cat_group"].values, "stress_corridor_24h": X["stress_corridor_24h"].values,
            "sched_min_from_origin": X["sched_min_from_origin"].values,
            "event_date": X["sched_event"].dt.tz_convert(IST).dt.date.values, "resid": (X["delay"] - X["pred"]).values,
            "train_number": X["train_number"].values, "start_date": X["start_date"].values,
            "station_code": X["station_code"].values, "kind": X["kind"].values}))
    return pd.concat(parts, ignore_index=True)


def leg_rows(pdays: pd.DataFrame, rows: pd.DataFrame, lead_h: np.ndarray) -> tuple[pd.DataFrame, pd.DataFrame]:
    t = pdays["l2_sched_dep"] - pd.to_timedelta(lead_h, unit="h")
    key = ["train_number", "start_date", "station_code", "kind"]
    l1 = pd.DataFrame({"train_number": pdays["leg1_train"].values, "start_date": pdays["l1_start_date"].values,
                       "station_code": pdays["station"].values, "kind": "arr", "t_override": t.reset_index(drop=True),
                       "_pd": np.arange(len(pdays))})
    l2 = pd.DataFrame({"train_number": pdays["leg2_train"].values, "start_date": pdays["l2_start_date"].values,
                       "station_code": pdays["station"].values,
                       "kind": np.where(pdays["label_quality_run"] == "exact", "dep", "arr"),
                       "t_override": t.reset_index(drop=True), "_pd": np.arange(len(pdays))})
    return l1.merge(rows, on=key, how="left"), l2.merge(rows, on=key, how="left")


def predict_pairdays(df, se, rows, h, i, rng, q, pool, edges, paired, rates, pooled, b1, variants):
    """Point-in-time FARE p_raw and baselines B0/B1/B2 for pair-days `df` at horizon h."""
    cal = df
    lead = (rng.uniform(0.5, 12.0, size=len(cal)) if h == "H0" else np.full(len(cal), OFFSET_H[h]))
    L1, L2 = leg_rows(cal, rows, lead)
    ok = L1["delay"].notna().to_numpy() & L2["delay"].notna().to_numpy()
    F1 = build(se, L1[ok].drop(columns=["delay"]).assign(delay=L1.loc[ok, "delay"]), h, seed=SEED + 10 + i, q_missing=q)
    F2 = build(se, L2[ok].drop(columns=["delay"]).assign(delay=L2.loc[ok, "delay"]), h, seed=SEED + 20 + i, q_missing=q)
    bst = lgb.Booster(model_file=str(MODEL / f"lgb_{h}.txt")) if variants[h] != "med7" else None
    for F in (F1, F2):
        F["base"] = base_of(F, h)
        F["pred"] = predict(bst, F, h)
    both = F1[["_pd", "pred", "cat_group", "stress_corridor_24h", "sched_min_from_origin", "med7"] +
              (["live_delay", "has_live"] if h == "H0" else [])].merge(
        F2[["_pd", "pred", "cat_group", "sched_min_from_origin", "med7"]], on="_pd", suffixes=("_1", "_2"))
    ev = cal.iloc[both["_pd"].to_numpy()].reset_index(drop=True)
    both = both.reset_index(drop=True)
    sb = stress_band(both["stress_corridor_24h"], edges)
    p_raw = np.empty(len(both))
    for j, r in both.iterrows():
        e = pool.draw_pair(rng, h, int(sb[j]), [(r["cat_group_1"], int(sb[j]), int(dist_band([r["sched_min_from_origin_1"]])[0])),
                                                (r["cat_group_2"], int(sb[j]), int(dist_band([r["sched_min_from_origin_2"]])[0]))],
                           paired=paired)
        p_raw[j] = miss_probability(r["pred_1"], r["pred_2"], ev.loc[j, "sched_slack_run_min"], e)
    ev["p_raw"] = p_raw
    ev["p_b0"] = ev["pair_id"].map(rates).fillna(pooled)
    ev["l1_med7"], ev["l2_med7"] = both["med7_1"], both["med7_2"]
    okb1 = ev["l1_med7"].notna()
    ev["p_b1"] = np.where(okb1, b1.predict(ev.fillna({"l1_med7": 0})), ev["p_b0"])
    cur = both["live_delay"].where(both["has_live"] == 1, both["med7_1"]) if h == "H0" else both["med7_1"]
    ev["p_b2"] = (cur.fillna(0).to_numpy() > ev["sched_slack_run_min"].to_numpy() - 30).astype(float)

    return ev, ok

def main() -> None:
    rng = np.random.default_rng(SEED)
    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    q = json.loads((ROOT / "eval" / "feed_q.json").read_text())["pooled"]["q"]
    variants = json.loads((MODEL / "variants.json").read_text())

    # ---------------- residual pool
    pool_df = pool_rows()
    edges = stress_edges(pool_df["stress_corridor_24h"])
    pool = ResidualPool(pool_df, edges)
    pool_df.drop(columns=["train_number", "start_date", "station_code", "kind"]).to_parquet(
        MODEL / "residual_pool.parquet", index=False)
    (MODEL / "pool_meta.json").write_text(json.dumps({"stress_edges": edges, "dist_edges_min": [360.0, 840.0],
                                                      "min_bucket": 200, "n_draws": N_DRAWS}, indent=2))

    # ---------------- pair-days (development only)
    pdays = pd.read_parquet(PROCESSED / "pair_days.parquet")
    pdays = pdays[(pdays["source"] == "kaggle") & ~pdays["protected"] & pdays["labelled"]].copy()
    pdays["missed"] = pdays["missed"].astype(bool)

    # ---------------- E6: same-date residual correlation between legs (Dec folds, H1)
    dec = pdays[(pdays["service_date"] >= dt.date(2025, 12, 1)) & (pdays["service_date"] <= dt.date(2025, 12, 31))]
    pr = pool_df[pool_df["horizon"] == "H1"].drop_duplicates(["train_number", "start_date", "station_code", "kind"])
    k = ["train_number", "start_date", "station_code", "kind"]
    a = dec.assign(train_number=dec["leg1_train"], start_date=dec["l1_start_date"], station_code=dec["station"],
                   kind="arr").merge(pr[k + ["resid"]], on=k)
    b = dec.assign(train_number=dec["leg2_train"], start_date=dec["l2_start_date"], station_code=dec["station"],
                   kind=np.where(dec["label_quality_run"] == "exact", "dep", "arr")).merge(pr[k + ["resid"]], on=k)
    e6 = a[["pair_id", "service_date", "resid"]].merge(b[["pair_id", "service_date", "resid"]],
                                                        on=["pair_id", "service_date"], suffixes=("_1", "_2"))
    rho = float(np.corrcoef(e6["resid_1"], e6["resid_2"])[0, 1])
    paired = rho >= 0.1
    report = {"version": VERSION, "seed": SEED, "E6": {"corr": rho, "n": int(len(e6)), "paired_draws": bool(paired)},
              "stress_edges": edges, "variants": variants, "horizons": {}}

    # ---------------- baselines fit <= 2025-12-31
    fit_end = dt.date(2025, 12, 31)
    rates, pooled = b0_rates(pdays[pdays["service_date"] <= fit_end])
    b1 = Logistic.from_json(json.loads((ROOT / "models" / "baseline-v1" / "b1.json").read_text()))

    cal_lo, cal_hi = window("calibration")
    cal = pdays[(pdays["service_date"] >= cal_lo) & (pdays["service_date"] <= cal_hi)].reset_index(drop=True)
    rows = target_rows(se)
    gates = {}
    for i, h in enumerate(("H3", "H1", "H0")):
        ev, ok = predict_pairdays(cal, se, rows, h, i, rng, q, pool, edges, paired, rates, pooled, b1, variants)
        hx = {"pair_days_scored": int(len(ev)), "pair_days_without_leg_rows": int((~ok).sum())}
        for lq in ("exact", "approximate"):
            g = ev[ev["label_quality_run"] == lq].copy()
            y = g["missed"].astype(float).to_numpy()
            if lq == "exact":
                method, scores = choose(g["p_raw"].to_numpy(), y, g["service_date"].to_numpy(), seed=SEED)
                g["p_cal"] = cross_fit(g["p_raw"], y, g["service_date"], method, seed=SEED)
                calib = Calibrator(method).fit(g["p_raw"].to_numpy(), y)
                (MODEL / f"calibration_{h}.json").write_text(json.dumps(calib.to_json()))
                hx["calibration"] = {"chosen": method, "cv_logloss": scores}
            else:
                calib = Calibrator.from_json(json.loads((MODEL / f"calibration_{h}.json").read_text()))
                g["p_cal"] = calib(g["p_raw"].to_numpy())
            res = {"n": int(len(g)), "events": int(y.sum()), "dates": int(g["service_date"].nunique()),
                   "brier": {c: brier(g[c], y) for c in ("p_raw", "p_cal", "p_b0", "p_b1", "p_b2")},
                   "ece": {c: ece(g[c], y) for c in ("p_raw", "p_cal", "p_b0", "p_b1")},
                   "logloss_cal": logloss(g["p_cal"].to_numpy(), y),
                   "reliability_cal": reliability(g["p_cal"], y)}
            best = min(("p_b0", "p_b1", "p_b2"), key=lambda c: res["brier"][c])
            res["best_baseline"] = best
            res["vs_best_baseline"] = date_bootstrap_diff(g, "p_cal", best, "missed", "service_date", seed=SEED)
            res["vs_b0"] = date_bootstrap_diff(g, "p_cal", "p_b0", "missed", "service_date", seed=SEED)
            hx[lq] = res
        ex = hx["exact"]
        g4 = ex["vs_best_baseline"]["hi"] < 0
        g5 = ex["ece"]["p_cal"] <= 0.05 and ex["vs_b0"]["hi"] < 0 and ex["events"] >= 25
        level = "probability" if (g4 and g5) else ("band" if ex["vs_b0"]["hi"] < 0 else "facts")
        gates[h] = {"G4": "pass" if g4 else "fail", "G5": "pass" if g5 else "fail", "evidence_level": level}
        hx["gates"] = gates[h]
        report["horizons"][h] = hx
        print(h, json.dumps({"brier": ex["brier"], "ece_cal": ex["ece"]["p_cal"], "best": ex["best_baseline"],
                             "vs_best": ex["vs_best_baseline"], "gates": gates[h],
                             "calib": hx["calibration"]["chosen"]}, default=str))
    report["gate_rules"] = {"G4": "exact pairs, calibrated cross-fitted FARE vs best of B0/B1/B2, date-bootstrap 95% CI of Brier diff below zero",
                            "G5": "exact pairs: ECE<=0.05, Brier vs B0 CI below zero, >=25 misses"}
    (MODEL / "gates.json").write_text(json.dumps(gates, indent=2))
    (ROOT / "reports" / "fare_dev_gates.json").write_text(json.dumps(report, indent=2, default=str))
    print("E6", report["E6"])


if __name__ == "__main__":
    main()
