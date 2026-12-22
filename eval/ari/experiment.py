"""FM-ARI stage-2 experiment harness: original replay, metrics and records, plus named
counterfactual variants and a per-journey attribution observer. Development data only.

  OMP_NUM_THREADS=1 python -m eval.ari.experiment --exp E1 --model baseline \
      --model-dir <dir> --stop-events <dev slice> --variant A00 --scenarios base \
      --start 2026-01-01 --end 2026-01-15 --attribution --out <dir outside reports/>

Order of checks (nothing is read before they pass): window -> dev-only file -> model
manifest -> population hash. Outcomes: the replay document carries them, and they are
reduced to records by the ORIGINAL ``journey_record`` after each replay finishes. The
attribution observer never sees outcomes; its per-journey summary is joined to the
outcome only in the analysis step (``eval.ari.attribution``).

Variants are counterfactual screens. They are applied by patching module attributes in
this process only (before the worker pool forks), never in production code, and every
patch is listed in the run manifest. The production defaults are untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")   # LightGBM + fork deadlocks otherwise (stage 1)

from eval.ari.isolation import (IsolationError, check_dev_only_file, check_window, sha256_file,
                                verify_model_dir)

ROOT = Path(__file__).resolve().parents[2]
USEFUL_MIN = 60.0

# --------------------------------------------------------------------------------------
# variants: name -> dict of knobs. A00 = original. Every knob defaults to "original".

VARIANTS: dict[str, dict] = {
    "A00": {},
    "B01": {"esc_min_live": 1},                       # AlertConfig.escalate_min_live_reports=1; clearing unchanged
    "B01patch": {"esc_single_live": True},            # stage-2 screening form of B01 (module patch), kept for reproduction
    "B02": {"esc_no_span": True},                     # two distinct reports, no 15-min span
    "B03": {"fresh_mult": 1.5},
    "B04": {"fresh_mult": 2.0},
    "B05": {"ideal_feed": True},
    "B06": {"poll15": True},                          # a4 only: 15-min interval while eligible
    "B07a": {"shadow": "band_internal"},              # diagnostic: band from internal score at all horizons
    "B07b": {"shadow": "prob_no_single"},             # diagnostic: probability thresholds, no 0.8 shortcut
    "B07c": {"shadow": "prob_single"},                # diagnostic: probability thresholds with shortcut
}


def parse_variant(spec: str) -> dict:
    """'A00' | 'B01' | 'B01+B04' (union of knobs, refuses conflicting values)."""
    out: dict = {}
    for name in spec.split("+"):
        if name not in VARIANTS:
            raise SystemExit(f"unknown variant {name!r}; known: {sorted(VARIANTS)}")
        for k, v in VARIANTS[name].items():
            if k in out and out[k] != v:
                raise SystemExit(f"variant {spec}: conflicting {k}")
            out[k] = v
    return out


def apply_variant(knobs: dict) -> list[str]:
    """Patch module attributes for this process. Returns a description of each patch."""
    from fare import alerts, polling
    done = []
    orig_streak = alerts._streak_satisfied

    if knobs.get("esc_single_live") or knobs.get("esc_no_span"):
        single, nospan = bool(knobs.get("esc_single_live")), bool(knobs.get("esc_no_span"))

        def _streak(streak, cfg, need_gap):
            # need_gap=True is only ever passed on the escalation path (_on_elevated);
            # clearing calls need_gap=False and is left exactly as it was.
            if need_gap:
                live = [x for x in streak if x.kind == "live" and x.report_time]
                if single and len(live) >= 1:
                    return True          # one fresh, new, qualifying live report; no span test
                if nospan:
                    return orig_streak(streak, cfg, False)
            return orig_streak(streak, cfg, need_gap)
        alerts._streak_satisfied = _streak
        done.append(f"alerts._streak_satisfied escalation-only: single_live={single} no_span={nospan}")

    if knobs.get("fresh_mult"):
        m = float(knobs["fresh_mult"])

        def _fresh(age_min, delta_min, _m=m):
            if age_min is None:
                return False
            d = polling.hard_deadline(delta_min)
            return d is not None and age_min <= d * _m
        polling.is_fresh = _fresh
        done.append(f"polling.is_fresh deadline x{m} (poll schedule unchanged)")

    if knobs.get("poll15"):
        orig_eff = polling.effective_interval

        def _eff(delta_min, p=None, band=None):
            return None if orig_eff(delta_min, p, band) is None else polling.MIN_INTERVAL
        polling.effective_interval = _eff
        done.append("polling.effective_interval = 15 min wherever A4 polls")
    return done


class ShadowModel:
    """Diagnostic-only wrapper: re-expresses the model's own internal score through a
    different evidence level. Never used outside replay; no score leaves the record."""

    def __init__(self, inner, mode: str):
        self.inner, self.mode = inner, mode
        self.version = f"{inner.version}+shadow-{mode}"

    def evaluate(self, ctx):
        from fare.ladder import band_for
        out = self.inner.evaluate(ctx)
        p = out.p_internal
        if p is None:
            return out
        if self.mode == "band_internal":
            return replace(out, evidence_level="band", band=band_for(p), p=None)
        return replace(out, evidence_level="probability", band=band_for(p), p=round(p, 4))


# --------------------------------------------------------------------------------------
# attribution observer (no outcomes)

class AttributionObserver:
    """Reduces the tick stream of one replay to a per-journey summary, ticks at least
    60 minutes before scheduled leg-2 departure only (later alerts cannot count)."""

    def __init__(self):
        self.c = Counter()
        self.rej = Counter()
        self.blk = Counter()
        self.first = {}
        self.max_esc = 0
        self.max_p = None

    def on_tick(self, t):
        if t.delta_to_connection_min < USEFUL_MIN:
            return
        c = self.c
        c["ticks"] += 1
        signal = t.evidence_level in ("band", "probability") and t.obs_kind in ("live", "forecast")
        hi = t.band == "high"
        c["used_live"] += t.used_live
        c["kind_live"] += t.obs_kind == "live"
        c["kind_forecast"] += t.obs_kind == "forecast"
        c["live_fresh"] += t.obs_kind == "live" and t.obs_fresh
        c["leg1_fresh"] += bool(t.legs[0].fresh)
        c["leg2_fresh"] += bool(t.legs[1].fresh)
        c["signal"] += signal
        c["high"] += signal and hi
        c["high_live_fresh"] += hi and t.obs_kind == "live" and t.obs_fresh
        c["high_live_fresh_new"] += hi and t.obs_kind == "live" and t.obs_fresh and t.is_new
        c["elevated"] += t.state_after == "elevated"
        if t.p_internal is not None:
            self.max_p = t.p_internal if self.max_p is None else max(self.max_p, t.p_internal)
        for k, cond in (("signal", signal), ("high", signal and hi),
                        ("high_live_fresh_new", hi and t.obs_kind == "live" and t.obs_fresh and t.is_new),
                        ("elevated", t.state_after == "elevated")):
            if cond and k not in self.first:
                self.first[k] = round(t.delta_to_connection_min, 1)
        self.max_esc = max(self.max_esc, len(t.esc_after))
        self.rej[str(t.actual_rejection)] += 1
        for b in t.blockers:
            self.blk[b] += 1

    def summary(self) -> dict:
        return {"counts": dict(self.c), "first_min_before": self.first, "max_esc": self.max_esc,
                "max_p_internal": None if self.max_p is None else round(self.max_p, 4),
                "rejections": dict(self.rej), "blockers": dict(self.blk)}


# --------------------------------------------------------------------------------------

_G: dict = {}


def _work(task):
    from eval.alert_metrics import journey_record
    from fare.replay import ReplayConfig, run_replay
    from fare.replay_io import direction
    jn, pol, sc_name, seed = task
    j, s1, s2 = _G["inputs"][jn]
    cfg = ReplayConfig(_G["scenarios"][sc_name], seed, policy=pol, include_frames=False,
                       alert_cfg=_G["alert_cfg"])
    obs = AttributionObserver() if _G["attribution"] else None
    doc = run_replay(j, s1, s2, _G["history"], _G["model"], cfg, None, observer=obs)
    rec = journey_record(doc)
    rec["direction"] = direction(j.leg1.board_station, j.change_station, j.leg2.alight_station)
    if obs is not None:
        rec["attr"] = obs.summary()
    return rec


def records_sha256(records) -> str:
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--model", choices=("baseline", "fare"), required=True)
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--stop-events", required=True)
    ap.add_argument("--population", default=str(ROOT / "eval" / "population.parquet"))
    ap.add_argument("--q-file", default=str(ROOT / "eval" / "feed_q.json"))
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--end", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--variant", default="A00")
    ap.add_argument("--scenarios", default="base")
    ap.add_argument("--policies", default="a4,fixed_120")
    ap.add_argument("--seeds", default="101,202,303,404,505")
    ap.add_argument("--attribution", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    out = Path(a.out).resolve()
    if (ROOT / "reports") in out.parents or out == ROOT / "reports":
        raise IsolationError("bulk outputs never go under reports/")
    check_window(a.start, a.end)                               # 1 before any file is opened
    slice_meta = check_dev_only_file(a.stop_events)            # 2
    model_meta = verify_model_dir(a.model_dir)                 # 3
    pop_sha = sha256_file(a.population)                        # 4
    want = (ROOT / "eval" / "population.sha256").read_text().split()[0]
    if pop_sha != want:
        raise IsolationError("population hash mismatch")
    knobs = parse_variant(a.variant)
    out.mkdir(parents=True, exist_ok=False)

    from eval.ari.snapshot import snapshot
    snap = snapshot(ROOT, out)
    import time
    import pandas as pd
    from fare.alerts import AlertConfig
    from fare.feedsim import LatencyDist, Scenario, make_scenarios
    from fare.model_api import HistoryIndex
    from fare.replay_io import RunIndex, journeys_from_population, stop_events_from_df
    t0 = time.time()
    sdf = pd.read_parquet(a.stop_events)
    rows = stop_events_from_df(sdf)
    idx = RunIndex(rows)
    pop = pd.read_parquet(a.population)
    pop = pop[pop["label_quality"] == "exact"]
    qj = json.load(open(a.q_file))["pooled"]
    q, q_src = float(qj["q"]), f"feed_q.json (pooled, n={qj.get('n')})"
    scenarios = make_scenarios(q, q_src)
    if knobs.get("ideal_feed"):
        scenarios = {k: Scenario(k, LatencyDist.uniform(0, 0, "B05 ideal: zero latency"), 0.0, "B05 ideal: no missing reports")
                     for k in scenarios}
    if a.model == "baseline":
        from fare.engine import BaselineEngine
        model = BaselineEngine(a.model_dir)
    else:
        from eval.ari.models import DevFareRiskModel
        model = DevFareRiskModel(a.model_dir, stop_events=sdf)
    del sdf
    alert_cfg = AlertConfig()
    if knobs.get("esc_min_live"):
        alert_cfg = replace(alert_cfg, escalate_min_live_reports=int(knobs["esc_min_live"]))
    if knobs.get("shadow"):
        model = ShadowModel(model, knobs["shadow"])
        if knobs["shadow"] == "prob_no_single":
            alert_cfg = replace(alert_cfg, alert_single_p=1.01)
    patches = apply_variant(knobs)
    inputs = [(j, idx.run(j.leg1.train_number, j.leg1.start_date), idx.run(j.leg2.train_number, j.leg2.start_date))
              for j in journeys_from_population(pop, idx, a.start, a.end)]
    _G.update(inputs=inputs, scenarios=scenarios, history=HistoryIndex(rows), model=model,
              alert_cfg=alert_cfg, attribution=a.attribution)
    seeds = [int(s) for s in a.seeds.split(",")]
    tasks = [(jn, pol, sc, seed) for jn in range(len(inputs)) for pol in a.policies.split(",")
             for sc in a.scenarios.split(",") for seed in seeds
             if not (knobs.get("poll15") and pol != "a4")]
    import multiprocessing as mp
    with mp.get_context("fork").Pool(a.workers) as pool:
        records = list(pool.imap(_work, tasks, chunksize=10))
    for r in records:
        r["variant"] = a.variant
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        for r in records:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    import resource
    manifest = {
        "experiment": a.exp, "variant": a.variant, "knobs": knobs, "patches": patches,
        "diagnostic_only": bool(knobs.get("shadow")),
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "argv": sys.argv,
        "config": {k: (str(v) if isinstance(v, dt.date) else v) for k, v in vars(a).items()},
        "alert_cfg": alert_cfg.__dict__, "source": snap,
        "inputs": {"stop_events_sha256": sha256_file(a.stop_events),
                   "stop_events_footer": {k: str(v) for k, v in slice_meta.items()},
                   "population_sha256": pop_sha, "q_file_sha256": sha256_file(a.q_file), "model": model_meta},
        "n_records": len(records), "records_sha256": records_sha256(records),
        "wall_s": round(time.time() - t0, 1),
        "max_rss_kib_self": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "max_rss_kib_children": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    print(json.dumps({"n_records": len(records), "wall_s": manifest["wall_s"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
