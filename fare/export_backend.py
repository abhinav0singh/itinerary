"""Export the baseline model and timetable in the backend's formats.

Writes (all under models/<version>/ unless noted):
  baseline.json  : {delay: {"<train>|<station>|arr|dep": {p10,p50,p90,n,as_of}}, default_delay, b1, b1_live}
  manifest.json  : merged with the backend schema (version, engine, files, evidence_cap,
                   variant_caps, gates, pairs, data_hash, created_at, calibration)
  timetable.json : services' tools/load_timetable.py format (also copied to data/processed/)
Every number comes from fare.train_baseline / data pipeline outputs.
Usage: python -m fare.export_backend baseline-v1
"""
from __future__ import annotations

import hashlib
import json
import sys

import pandas as pd

from .config import PROCESSED, ROOT, corridor, stations
from .history import MIN_RUNS

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _hhmm(m):
    if m is None or pd.isna(m):
        return None
    m = int(m)
    return f"{m // 60:02d}:{m % 60:02d}"


def timetable_json() -> dict:
    stops = pd.read_parquet(PROCESSED / "timetable_stops.parquet")
    trains = pd.read_parquet(PROCESSED / "timetable_trains.parquet")
    names = {c: s["name"] for c, s in corridor()["stations"].items()}
    out = []
    for t in trains.itertuples():
        st = stops[stops["train_number"] == t.train_number].sort_values("seq")
        out.append({
            "number": t.train_number, "name": t.train_name, "origin": st["station_code"].iloc[0],
            "category": t.category or None, "verified": bool(t.verified),
            "running_days": [DAYS[i] for i in t.operating_weekdays],
            "latest_observed_run": str(t.last_seen_running), "runs_28d": int(t.runs_28d),
            "stops": [{"seq": int(s.seq), "station_code": s.station_code,
                       "station_name": names.get(s.station_code),
                       "sched_arr": _hhmm(s.sched_arr_min), "sched_dep": _hhmm(s.sched_dep_min),
                       "arr_day_offset": None if pd.isna(s.arr_day_offset) else int(s.arr_day_offset),
                       "dep_day_offset": None if pd.isna(s.dep_day_offset) else int(s.dep_day_offset),
                       "distance_km": None} for s in st.itertuples()],
        })
    return {"timetable_version": stops["timetable_version"].iloc[0], "trains": out,
            "notes": ["station_name is filled only for corridor stations (the dataset has no names)",
                      "distance_km is null: the dataset has no distances"]}


def main(version: str) -> None:
    d = ROOT / "models" / version
    ranges = json.loads((d / "ranges.json").read_text())
    b1 = json.loads((d / "b1.json").read_text())["raw"]
    b1l = json.loads((d / "b1l.json").read_text())["raw"]
    levels = json.loads((d / "evidence.json").read_text())
    hist = pd.read_parquet(d / "history_last7.parquet")
    hist = hist[hist["station_code"].isin(stations())]
    delay = {}
    for (tr, stn, kind), g in hist.groupby(["train_number", "station_code", "kind"]):
        if len(g) < MIN_RUNS:
            continue
        med = float(g["delay"].median())
        r = ranges["l1_arr"] if kind == "arr" else ranges["l2_exact"]
        delay[f"{tr}|{stn}|{kind}"] = {"p10": round(med + r["q10"], 1), "p50": round(med, 1),
                                       "p90": round(med + r["q90"], 1), "n": int(len(g)),
                                       "as_of": str(g["start_date"].max())}
    model = {"delay": delay,
             "default_delay": {"p10": None, "p50": None, "p90": None},
             "b1": {"intercept": b1["intercept"], "slack": b1["coef"]["sched_slack_run_min"],
                    "leg1_delay": b1["coef"]["l1_med7"],
                    "note": "trained with leg1_delay = leg-1 last-7 median arrival delay at the change (no live)"},
             "b1_live": {"intercept": b1l["intercept"], "coef": b1l["coef"],
                         "note": "same-day with a fresh leg-1 live reading; features: sched_slack_run_min, "
                                 "live_delay, hrs_to_change (scheduled hours from the reading's station to "
                                 "the change), live_x_hrs = live_delay*hrs_to_change, l1_med7, l2_med7"},
             "ranges_residual_quantiles": ranges}
    (d / "baseline.json").write_text(json.dumps(model, indent=1))

    per = pd.read_csv(ROOT / "reports" / "g1_per_pair.csv")
    pop = pd.read_parquet(ROOT / "eval" / "population.parquet")
    known = per.loc[per["dev_days"] >= 8, "pair_id"]
    pk = pop.set_index("pair_id").loc[known]
    pairs = sorted(f"{r.leg1_train}-{r.leg2_train}-{r.station}" for r in pk.itertuples())
    g1 = json.loads((ROOT / "reports" / "g1_audit.json").read_text())

    tt = timetable_json()
    (d / "timetable.json").write_text(json.dumps(tt))
    (PROCESSED / "timetable.json").write_text(json.dumps(tt))

    man = json.loads((d / "manifest.json").read_text())
    cap_nolive = levels["H1"]
    man.update({
        "version": version, "engine": "baseline", "files": {"model": "baseline.json"},
        "evidence_cap": cap_nolive,
        "variant_caps": {"primary": cap_nolive, "baseline": cap_nolive, "no_weather": cap_nolive,
                         "h1_sameday": levels["H0"], "h0_live": levels["H0_live"]},
        "evidence_levels_by_horizon": levels,
        "gates": {"G1": "pass" if g1["G1_pass"] else "fail", "G3": "pending", "G4": "pending", "G5": "pending"},
        "pairs": pairs, "created_at": man.get("created_utc"), "calibration": "none",
        "all_files_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                             for f in sorted(d.iterdir()) if f.name != "manifest.json"},
    })
    (d / "manifest.json").write_text(json.dumps(man, indent=2))
    print({"delay_keys": len(delay), "pairs_known": len(pairs), "caps": man["variant_caps"],
           "timetable_trains": len(tt["trains"])})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline-v1")
