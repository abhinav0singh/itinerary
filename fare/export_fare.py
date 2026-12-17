"""Finish models/fare-v1/: serving files + backend manifest. Usage: python -m fare.export_fare"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import subprocess

import pandas as pd

from .config import PROCESSED, ROOT, stations
from .fare_engine import StressIndex
from .train import VERSION


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def add_fog_proxy(man: dict) -> None:
    """Fog proxy block in the backend schema; present only when G3 passed."""
    fp = json.loads((ROOT / "models" / "fogproxy-v1.json").read_text())
    g3 = json.loads((ROOT / "reports" / "g3_fogproxy.json").read_text())
    man["gates"]["G3"] = "pass" if g3["G3_pass"] else "fail"
    man["weather_in_delay_models"] = False
    man["weather_note"] = "reports/weather_ablation.json: no measurable gain; no-weather variant ships"
    if g3["G3_pass"]:
        man["fog_proxy"] = {k: fp[k] for k in ("intercept", "coef", "band_low_max", "band_high_min", "threshold",
                                                "lead_day", "window_ist", "units", "features")}
        man["fog_proxy"]["e3_note"] = g3.get("G3_note", "")


def main() -> None:
    d = ROOT / "models" / VERSION
    base = ROOT / "models" / "baseline-v1"
    for f in ("history_last7.parquet", "sched_offsets.parquet", "timetable_stops.parquet", "timetable_trains.parquet",
              "timetable.json"):
        shutil.copy(base / f, d / f)
    rep = json.loads((ROOT / "reports" / "fare_dev_gates.json").read_text())
    meta = json.loads((d / "pool_meta.json").read_text())
    meta["paired"] = rep["E6"]["paired_draws"]
    (d / "pool_meta.json").write_text(json.dumps(meta, indent=2))

    se = pd.read_parquet(PROCESSED / "stop_events.parquet")
    n = se[se["source"] == "ntes"]
    as_of = n[["act_arr", "act_dep"]].max(axis=1).max()
    si = StressIndex(n)
    snap = {"as_of": as_of.isoformat(), "source": "NTES config, latest published day", "window_h": 24,
            "corridor": {}, "by_station": {}}
    c = si.at(as_of + pd.Timedelta(seconds=1), stations()[0])
    snap["corridor"] = {"mean": c["stress_corridor_24h"], "n": c["stress_corridor_n"]}
    for s in stations():
        r = si.at(as_of + pd.Timedelta(seconds=1), s)
        snap["by_station"][s] = {"mean": None if pd.isna(r["stress_station_24h"]) else r["stress_station_24h"],
                                 "n": r["stress_station_n"]}
    (d / "stress_snapshot.json").write_text(json.dumps(snap, indent=2, default=float))

    gates = json.loads((d / "gates.json").read_text())
    g1 = json.loads((ROOT / "reports" / "g1_audit.json").read_text())
    base_man = json.loads((base / "manifest.json").read_text())
    level_of = {h: gates[h]["evidence_level"] for h in gates}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or None
    man = {
        "version": VERSION, "model_version": VERSION, "engine": "fare",
        "files": {f.name: f.name for f in sorted(d.iterdir()) if f.name != "manifest.json"},
        "evidence_cap": level_of["H1"],
        "variant_caps": {"primary": level_of["H1"], "no_weather": level_of["H1"], "h1_sameday": level_of["H0"],
                         "h0_live": level_of["H0"], "baseline": base_man["variant_caps"]["baseline"]},
        "evidence_levels_by_horizon": level_of,
        "gates": {"G1": "pass" if g1["G1_pass"] else "fail", "G3": "pending",
                  "G4": {h: gates[h]["G4"] for h in gates}, "G5": {h: gates[h]["G5"] for h in gates}},
        "gate_note": "G4/G5 per horizon on development data (1-15 Jan 2026, exact pairs); test window unscored",
        "pairs": base_man["pairs"],
        "calibration": {h: json.loads((d / f"calibration_{h}.json").read_text())["method"] for h in ("H3", "H1", "H0")},
        "variants": json.loads((d / "variants.json").read_text()),
        "git_commit": commit, "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "data_hash": base_man["data_hash"], "seed": rep["seed"],
        "files_sha256": {f.name: _sha(f) for f in sorted(d.iterdir()) if f.name != "manifest.json"},
        "metrics_reports": ["reports/fare_delay_dev.json", "reports/fare_dev_gates.json"],
    }
    add_fog_proxy(man)
    (d / "manifest.json").write_text(json.dumps(man, indent=2))
    print(json.dumps({k: man[k] for k in ("evidence_cap", "variant_caps", "gates", "calibration", "variants")}, indent=1))


if __name__ == "__main__":
    main()
