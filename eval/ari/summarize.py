"""Summaries of FM-ARI run records (post-run; outcomes come from the records' own join).

  python -m eval.ari.summarize --ref <dir A> [--cand <dir B>] --out <json>

Per (policy, scenario, label_quality, seed): the ORIGINAL seed_metrics (unchanged metric
code), plus the split of undetected disruptions into never-alerted and late-alerted
(first alert < 60 min before scheduled leg-2 departure).

With --cand: paired comparison on the journeys both runs share, keyed by the
model-independent (pair_id, service_date). Seeds are averaged within a journey first;
uncertainty is a service-date-clustered bootstrap of the paired difference.
"""
from __future__ import annotations

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from eval.alert_metrics import USEFUL_ALERT_MIN, seed_metrics


def load(d: str | Path) -> list[dict]:
    with gzip.open(Path(d) / "records.jsonl.gz", "rt") as f:
        return [json.loads(x) for x in f]


def _undetected_split(recs):
    missed = [r for r in recs if r["missed"]]
    never = sum(1 for r in missed if r["first_alert_min_before"] is None)
    late = sum(1 for r in missed if r["first_alert_min_before"] is not None
               and r["first_alert_min_before"] < USEFUL_ALERT_MIN)
    return {"n_missed": len(missed), "never_alerted": never, "late_alerted": late,
            "detected": len(missed) - never - late}


def per_cell(records: list[dict]) -> dict:
    g = defaultdict(list)
    for r in records:
        if r["missed"] is None:
            continue
        g[(r["policy"], r["scenario"], r["label_quality"], r["seed"])].append(r)
    out: dict = {}
    for (pol, sc, lq, seed), rs in sorted(g.items()):
        cell = out.setdefault(pol, {}).setdefault(sc, {}).setdefault(lq, {"per_seed": {}})
        cell["per_seed"][str(seed)] = {**seed_metrics(rs), **_undetected_split(rs)}
    for pol in out.values():
        for sc in pol.values():
            for cell in sc.values():
                ps = cell["per_seed"]
                keys = [k for k in next(iter(ps.values())) if isinstance(next(iter(ps.values()))[k], (int, float))]
                cell["median_over_seeds"] = {k: median(v[k] for v in ps.values() if v[k] is not None)
                                             for k in keys if any(v[k] is not None for v in ps.values())}
                cell["range_over_seeds"] = {k: [min(v[k] for v in ps.values() if v[k] is not None),
                                                max(v[k] for v in ps.values() if v[k] is not None)]
                                            for k in keys if any(v[k] is not None for v in ps.values())}
    return out


def _journey_rates(records, pol, sc, lq="exact"):
    """journey -> (service_date, missed, detection share over seeds, alerted share, false-alert share)."""
    g = defaultdict(list)
    for r in records:
        if r["policy"] == pol and r["scenario"] == sc and r["label_quality"] == lq and r["missed"] is not None:
            g[(r["pair_id"], r["service_date"])].append(r)
    out = {}
    for k, rs in g.items():
        det = [r["first_alert_min_before"] is not None and r["first_alert_min_before"] >= USEFUL_ALERT_MIN for r in rs]
        out[k] = {"date": k[1], "missed": rs[0]["missed"], "n_seeds": len(rs),
                  "detected": float(np.mean(det)), "alerted": float(np.mean([r["alerted"] for r in rs]))}
    return out


def paired(ref, cand, pol, sc, lq="exact", n_boot=10000, rng_seed=20261219) -> dict:
    a, b = _journey_rates(ref, pol, sc, lq), _journey_rates(cand, pol, sc, lq)
    keys = sorted(set(a) & set(b))
    miss_keys = [k for k in keys if a[k]["missed"]]
    if any(a[k]["missed"] != b[k]["missed"] for k in keys):
        raise ValueError("outcome labels differ between runs for the same journey")
    dates = sorted({a[k]["date"] for k in keys})
    by_date = defaultdict(list)
    for k in keys:
        by_date[a[k]["date"]].append(k)

    def stats(ks):
        m = [k for k in ks if a[k]["missed"]]
        if not m:
            return None
        und_a = 1 - np.mean([a[k]["detected"] for k in m])
        und_b = 1 - np.mean([b[k]["detected"] for k in m])
        return und_b - und_a

    rng = np.random.default_rng(rng_seed)
    boots = []
    for _ in range(n_boot):
        pick = rng.choice(len(dates), size=len(dates), replace=True)
        ks = [k for i in pick for k in by_date[dates[i]]]
        s = stats(ks)
        if s is not None:
            boots.append(s)
    rec = sum(1 for k in miss_keys if b[k]["detected"] > a[k]["detected"])
    lost = sum(1 for k in miss_keys if b[k]["detected"] < a[k]["detected"])
    return {
        "policy": pol, "scenario": sc, "label_quality": lq, "journeys_shared": len(keys),
        "journeys_only_ref": len(set(a) - set(b)), "journeys_only_cand": len(set(b) - set(a)),
        "missed_journeys": len(miss_keys), "service_dates": len(dates),
        "missed_disruption_rate_ref_pooled": 1 - float(np.mean([a[k]["detected"] for k in miss_keys])),
        "missed_disruption_rate_cand_pooled": 1 - float(np.mean([b[k]["detected"] for k in miss_keys])),
        "diff_cand_minus_ref": stats(keys),
        "diff_ci95_date_clustered": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
        "n_boot": n_boot, "rng_seed": rng_seed,
        "journeys_detection_up": rec, "journeys_detection_down": lost,
        "journeys_detection_same": len(miss_keys) - rec - lost,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--cand")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    ref = load(a.ref)
    out = {"ref": a.ref, "ref_cells": per_cell(ref)}
    if a.cand:
        cand = load(a.cand)
        out["cand"] = a.cand
        out["cand_cells"] = per_cell(cand)
        cells = sorted({(r["policy"], r["scenario"]) for r in cand} & {(r["policy"], r["scenario"]) for r in ref})
        out["paired"] = [paired(ref, cand, p, s) for p, s in cells]
    Path(a.out).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
