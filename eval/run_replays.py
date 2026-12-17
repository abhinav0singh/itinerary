"""Build replay files and alert metrics across the A1 feed scenarios.

  # synthetic sample (frontend fixtures, CI smoke):
  python -m eval.run_replays --synthetic --out build/replays

  # development window, real data (thresholds are tuned here, base scenario):
  python -m eval.run_replays --stop-events data/processed/stop_events.parquet \
      --population eval/population.parquet --start 2026-01-01 --end 2026-01-15 --out build/replays

  # final test window: refused unless eval/freeze.json exists and --allow-test is given
  python -m eval.run_replays ... --start 2026-01-16 --end 2026-02-07 --allow-test

Writes:
  <out>/replays/<replay_id>/<scenario>.json   UI/API ReplayResponse (first seed, first policy)
  <out>/replays/index.json                    ReplayIndex for the Replay Lab picker
  <out>/alert_eval.json            metrics: median and range over seeds, exact and approximate apart
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date

from fare.feedsim import DEFAULT_SEEDS, LatencyDist, make_scenarios, measure_missing_share
from fare.reference_model import ReferenceModel
from fare.replay import ReplayConfig, run_replay, ENGINE_VERSION
from fare.replay_view import to_replay_response, write_response
from eval.alert_metrics import TARGETS, aggregate, journey_record
from fare.replay_io import direction


def _load_model(spec: str, model_dir: str | None = None):
    if spec == "reference":
        return ReferenceModel()
    mod, _, attr = spec.partition(":")
    m = __import__(mod, fromlist=[attr])
    cls = getattr(m, attr)
    return cls(model_dir) if model_dir else cls()


_G: dict = {}


def _work(task):
    jn, pol, sc_name, seed = task
    j, s1, s2 = _G["inputs"][jn]
    cfg = ReplayConfig(_G["scenarios"][sc_name], seed, policy=pol, synthetic=_G["synthetic"],
                       allow_test=_G["allow_test"], freeze_path=_G["freeze_path"],
                       provider_report_time_available=_G["prt"], include_frames=False)
    rec = journey_record(run_replay(j, s1, s2, _G["history"], _G["model"], cfg, _G["forecast"]))
    rec["direction"] = direction(j.leg1.board_station, j.change_station, j.leg2.alight_station)
    return rec


def _synthetic_inputs():
    from fare import synthetic as S
    out = []
    for d, prof in ((date(2026, 1, 5), (S.MISSED_LEG1, S.MISSED_LEG2)), (date(2026, 1, 6), (S.HELD_LEG1, S.HELD_LEG2))):
        j, a, b, h = S.synthetic_journey(d, *prof)
        out.append((j, a, b, h))
    hist = [r for x in out for r in x[3]]
    return [x[:3] for x in out], hist, S.synthetic_forecast(), (0.1, "SYNTHETIC placeholder q=0.1 (not measured)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--stop-events")
    ap.add_argument("--population")
    ap.add_argument("--start", type=date.fromisoformat)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--q", type=float, help="override missing-report share (else --q-file, else measured from NTES reported flags)")
    ap.add_argument("--q-file", help="feed_q.json from the data thread ({'q': x} or {'pooled': {'q': x, 'n': n}})")
    ap.add_argument("--latency-samples", help="JSON list of E2-measured latencies in minutes")
    ap.add_argument("--no-provider-report-time", action="store_true", help="E2 found no report-time field")
    ap.add_argument("--model", default="reference", help="'reference' or module:Class implementing RiskModel")
    ap.add_argument("--model-dir", help="passed to the model class constructor")
    ap.add_argument("--label-quality", default="exact,approximate", help="population classes to replay")
    ap.add_argument("--ui-per-outcome", type=int, default=3,
                    help="real data: write UI replay files for the first N missed and N connected journeys "
                         "(by pair_id, date) - development window only, for the A8 slice and UI work")
    ap.add_argument("--station-names", help="JSON {code: display name}; the dataset has no station names")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--scenarios", default="base,slow,patchy,degraded")
    ap.add_argument("--seeds", default=",".join(map(str, DEFAULT_SEEDS)))
    ap.add_argument("--policies", default="a4,fixed_120")
    ap.add_argument("--frames", default="first-seed", help="which runs are written as UI replay files: 'first-seed' (every scenario, first seed, first policy) or 'none'")
    ap.add_argument("--allow-test", action="store_true")
    ap.add_argument("--freeze-path", default="eval/freeze.json")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    train_names: dict = {}
    station_names: dict = json.load(open(a.station_names)) if a.station_names else {}
    if a.synthetic:
        inputs, history, forecast, (q, q_src) = _synthetic_inputs()
        from fare.synthetic import STATION_NAMES
        station_names = {**STATION_NAMES, **station_names}
        synthetic = True
    else:
        import pandas as pd
        from fare.replay_io import RunIndex, journeys_from_population, stop_events_from_df
        sdf = pd.read_parquet(a.stop_events) if a.stop_events.endswith(".parquet") else pd.read_csv(a.stop_events)
        rows = stop_events_from_df(sdf)
        if "train_name" in sdf.columns:
            nm = sdf[["train_number", "train_name"]].dropna().drop_duplicates("train_number")
            train_names = {str(k).zfill(5): v for k, v in zip(nm.train_number, nm.train_name) if v}
        del sdf
        idx = RunIndex(rows)
        pop = pd.read_parquet(a.population)
        pop = pop[pop["label_quality"].isin(a.label_quality.split(","))]
        if a.q is not None:
            q, q_src = a.q, "command-line override"
        elif a.q_file:
            qj = json.load(open(a.q_file))
            pooled = qj.get("pooled", qj)
            q, q_src = float(pooled["q"]), f"{os.path.basename(a.q_file)} (pooled, n={pooled.get('n')})"
        else:
            q, n = measure_missing_share((r for r in rows if r.source == "ntes"), None)
            q_src = f"measured: share of reported=false on {n} NTES stop rows"
        forecast = None  # TODO(model thread): ArchivedForecastSource from forecast_archive once G3 decides weather
        from fare.model_api import HistoryIndex
        history = HistoryIndex(rows)
        inputs = [(j, idx.run(j.leg1.train_number, j.leg1.start_date), idx.run(j.leg2.train_number, j.leg2.start_date))
                  for j in journeys_from_population(pop, idx, a.start, a.end)]
        synthetic = False

    base_lat = None
    if a.latency_samples:
        base_lat = LatencyDist.empirical(json.load(open(a.latency_samples)))
    scenarios = make_scenarios(q, q_src, base_lat)
    model = _load_model(a.model, a.model_dir)
    seeds = [int(s) for s in a.seeds.split(",")]
    policies = a.policies.split(",")

    rdir = os.path.join(a.out, "replays")
    os.makedirs(rdir, exist_ok=True)
    from fare.model_api import HistoryIndex
    if not isinstance(history, HistoryIndex):
        history = HistoryIndex(history)
    _G.update(inputs=inputs, scenarios=scenarios, synthetic=synthetic, allow_test=a.allow_test,
              freeze_path=a.freeze_path, prt=not a.no_provider_report_time, history=history, model=model,
              forecast=forecast)
    sc_names = a.scenarios.split(",")
    tasks = [(jn, pol, sc, seed) for jn in range(len(inputs)) for pol in policies for sc in sc_names for seed in seeds]
    if a.workers > 1 and len(tasks) > 50:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(a.workers) as pool:
            records = list(pool.imap(_work, tasks, chunksize=20))
    else:
        records = [_work(t) for t in tasks]

    # UI replay files (every scenario, first seed, first policy)
    if synthetic:
        ui = list(range(len(inputs)))
    else:
        first = {}
        for t, r in zip(tasks, records):
            # featured replays: forward-direction journeys only (no doubling back)
            if t[1:] == (policies[0], "base", seeds[0]) and r["missed"] is not None \
                    and r["direction"] == "forward":
                first.setdefault(r["missed"], []).append(t[0])
        def _pick(cands):
            # Delhi-end boardings first (the V4 storyboard journey), one per change station, then the rest
            cands = sorted(cands, key=lambda jn: (inputs[jn][0].leg1.board_station != "NDLS",
                                                  inputs[jn][0].pair_id, inputs[jn][0].service_date))
            out, seen = [], set()
            for jn in cands:
                if inputs[jn][0].change_station not in seen:
                    out.append(jn)
                    seen.add(inputs[jn][0].change_station)
            out += [jn for jn in cands if jn not in out]
            return out[:a.ui_per_outcome]
        ui = _pick(first.get(True, [])) + _pick(first.get(False, []))
    index: dict[str, dict] = {}
    if a.frames == "first-seed":
        for jn in ui:
            j, s1, s2 = inputs[jn]
            for sc_name in sc_names:
                cfg = ReplayConfig(scenarios[sc_name], seeds[0], policy=policies[0], synthetic=synthetic,
                                   allow_test=a.allow_test, freeze_path=a.freeze_path,
                                   provider_report_time_available=not a.no_provider_report_time)
                doc = run_replay(j, s1, s2, history, model, cfg, forecast)
                title = None
                if synthetic:
                    from fare.synthetic import STATION_NAMES as N
                    title = (f"SYNTHETIC: {N.get(j.leg1.board_station)} to {N.get(j.leg2.alight_station)} "
                             f"via {N.get(j.change_station)}")
                resp = to_replay_response(doc, title=title, train_names=train_names, station_names=station_names, selection={
                    "window": doc["window"],
                    "rule": ("synthetic fixture" if synthetic else
                             "development window, forward-direction exact journeys; per outcome, Delhi-end boardings first, "
                             "one per change station, then by pair_id and date "
                             "(A8 slice and UI work only; demo journeys are chosen after the test run)"),
                    "chosen_at": None})
                write_response(resp, rdir)
                e = index.setdefault(doc["replay_id"], {
                    "replay_id": doc["replay_id"], "title": resp["journey"]["title"],
                    "window": doc["window"], "pair_id": j.pair_id,
                    "service_date": j.service_date.isoformat(),
                    "outcome": (None if doc["outcome"]["missed"] is None
                                else ("missed" if doc["outcome"]["missed"] else "connected")),
                    "scenarios": [], "chosen_at": None, "synthetic": synthetic})
                e["scenarios"].append(sc_name)
    # default/featured: the first missed and the first connected journey in selection order
    for oc in ("missed", "connected"):
        for e in index.values():
            if e["outcome"] == oc:
                e["featured"] = True
                break
    with open(os.path.join(rdir, "index.json"), "w") as f:
        json.dump({"engine_version": ENGINE_VERSION, "replays": list(index.values())}, f, indent=1)
    report = {
        "engine_version": ENGINE_VERSION, "model_version": model.version, "synthetic": synthetic,
        "scenarios": {k: v.to_json() for k, v in scenarios.items()}, "seeds": seeds, "policies": policies,
        "window": {"start": a.start.isoformat() if a.start else None, "end": a.end.isoformat() if a.end else None},
        "n_replays": len(records),
        "records_sha256": hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest(),
        "targets": TARGETS,
        "results": aggregate(records),
        "direction_counts": {d: sum(1 for r in records if r["direction"] == d) for d in ("forward", "backtrack", "unknown")},
        "results_forward_only": aggregate([r for r in records if r["direction"] == "forward"]),
    }
    with open(os.path.join(a.out, "alert_eval.json"), "w") as f:
        json.dump(report, f, indent=1)
    print(f"{len(records)} replays, {len(index)} with frames -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
