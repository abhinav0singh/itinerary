"""Date-clustered bootstrap interval for one run's pooled missed-disruption rate.

  python -m eval.ari.rate_ci --run <dir> [--run <dir> ...] --out <json> [--threshold 0.30]

Pooled over seeds (every seed-run of a disrupted journey counts once); resampling unit is
the service date, so repeated seeds and journeys on one date are never treated as
independent. Also reports the bootstrap share of resamples at or under the threshold.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from eval.alert_metrics import USEFUL_ALERT_MIN
from eval.ari.summarize import load


def rate_ci(records, policy, scenario, threshold=0.30, n_boot=10000, rng_seed=20261220) -> dict:
    g = defaultdict(lambda: [0, 0])
    for r in records:
        if r["policy"] != policy or r["scenario"] != scenario or not r["missed"]:
            continue
        f = r["first_alert_min_before"]
        g[r["service_date"]][0] += 1
        g[r["service_date"]][1] += not (f is not None and f >= USEFUL_ALERT_MIN)
    if not g:
        return {}
    dates = sorted(g)
    tot = np.array([g[d][0] for d in dates])
    und = np.array([g[d][1] for d in dates])
    rng = np.random.default_rng(rng_seed)
    bs = np.empty(n_boot)
    for b in range(n_boot):
        i = rng.integers(0, len(dates), len(dates))
        bs[b] = und[i].sum() / tot[i].sum()
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return {"policy": policy, "scenario": scenario, "service_dates": len(dates),
            "seed_runs": int(tot.sum()), "pooled_missed_rate": float(und.sum() / tot.sum()),
            "ci95_date_clustered": [float(lo), float(hi)],
            "share_of_resamples_at_or_under_threshold": float(np.mean(bs <= threshold)),
            "threshold": threshold, "n_boot": n_boot, "rng_seed": rng_seed}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threshold", type=float, default=0.30)
    a = ap.parse_args(argv)
    res = []
    for d in a.run:
        recs = load(d)
        cells = sorted({(r["policy"], r["scenario"]) for r in recs})
        for pol, sc in cells:
            res.append({"run": Path(d).name, **rate_ci(recs, pol, sc, a.threshold)})
    Path(a.out).write_text(json.dumps(res, indent=1))
    for x in res:
        print(x["run"], x["policy"], x["scenario"], round(x["pooled_missed_rate"], 4),
              [round(v, 4) for v in x["ci95_date_clustered"]], x["share_of_resamples_at_or_under_threshold"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
