"""Real-data non-interference check for fare.diagnostics (development slice only).

  python -m eval.ari.noninterference --stop-events <dev slice> --models-root <dir> --n 24 --out <json>

For the first N journeys (sorted by pair_id, service_date) in 2026-01-01..15, base scenario,
seed 101, both policies, both models: run each replay with and without an observer and
require byte-identical replay documents. Writes only hashes and diagnostic counts; the
replay documents' outcome fields are not summarised.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from eval.ari.isolation import check_dev_only_file, check_window


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stop-events", required=True)
    ap.add_argument("--models-root", required=True)
    ap.add_argument("--population", default="eval/population.parquet")
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--out", required=True)
    ap.add_argument("--diag-out")
    a = ap.parse_args(argv)
    start, end = dt.date(2026, 1, 1), dt.date(2026, 1, 15)
    check_window(start, end)
    check_dev_only_file(a.stop_events)

    import pandas as pd
    from eval.ari.models import DevFareRiskModel
    from fare.diagnostics import ListObserver
    from fare.engine import BaselineEngine
    from fare.feedsim import make_scenarios
    from fare.model_api import HistoryIndex
    from fare.replay import ReplayConfig, run_replay
    from fare.replay_io import RunIndex, journeys_from_population, stop_events_from_df

    sdf = pd.read_parquet(a.stop_events)
    rows = stop_events_from_df(sdf)
    idx, hist = RunIndex(rows), HistoryIndex(rows)
    pop = pd.read_parquet(a.population)
    js = sorted(journeys_from_population(pop[pop["label_quality"] == "exact"], idx, start, end),
                key=lambda j: (j.pair_id, j.service_date))[: a.n]
    q = json.load(open("eval/feed_q.json"))["pooled"]["q"]
    sc = make_scenarios(q, "feed_q.json")["base"]
    models = {"baseline-v1": BaselineEngine(Path(a.models_root) / "baseline-v1"),
              "fare-v1": DevFareRiskModel(Path(a.models_root) / "fare-v1", stop_events=sdf)}
    res = {"n_journeys": len(js), "runs": 0, "identical": 0, "by_model": {}}
    diag_f = gzip.open(a.diag_out, "wt") if a.diag_out else None
    for name, m in models.items():
        c = {"ticks": 0, "facts_reason": Counter(), "blockers": Counter(), "actual_rejection": Counter(),
             "inputs_used": Counter()}
        for j in js:
            s1, s2 = idx.run(j.leg1.train_number, j.leg1.start_date), idx.run(j.leg2.train_number, j.leg2.start_date)
            for pol in ("a4", "fixed_120"):
                cfg = ReplayConfig(sc, 101, policy=pol, include_frames=True)
                plain = run_replay(j, s1, s2, hist, m, cfg)
                o = ListObserver()
                seen = run_replay(j, s1, s2, hist, m, cfg, observer=o)
                ha = hashlib.sha256(json.dumps(plain, sort_keys=True).encode()).hexdigest()
                hb = hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()
                res["runs"] += 1
                res["identical"] += int(ha == hb)
                for t in o.ticks:
                    c["ticks"] += 1
                    c["facts_reason"][str(t.facts_reason)] += 1
                    c["actual_rejection"][str(t.actual_rejection)] += 1
                    c["inputs_used"][",".join(t.inputs_used)] += 1
                    for b in t.blockers:
                        c["blockers"][b] += 1
                    if diag_f:
                        diag_f.write(json.dumps({"model": name, **t.to_json()}) + "\n")
        res["by_model"][name] = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in c.items()}
    if diag_f:
        diag_f.close()
    res["all_identical"] = res["runs"] == res["identical"]
    Path(a.out).write_text(json.dumps(res, indent=1))
    print(json.dumps({"runs": res["runs"], "identical": res["identical"]}))
    return 0 if res["all_identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
