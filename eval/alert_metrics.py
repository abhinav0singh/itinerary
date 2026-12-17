"""Alert metrics over replays (V4 'Alert metrics'; V4.1 A1 'Alert evaluation across feed scenarios').

Per scenario, every journey is replayed under each seed; each metric is computed
per seed over all journeys, then reported as the median and range across seeds.
Exact and approximate label classes are never pooled (A2): headline = exact.

Definitions (V4):
  lead time            missed connections with an alert: leg-2 scheduled departure - first alert
  missed-disruption    missed connections with no alert >= 60 min before leg-2 scheduled departure
  false-alert rate     alerted journeys that in fact connected / alerted journeys
  alert fatigue        mean alert emails per journey; share of journeys with an
                       alert -> all-clear -> alert flip-flop
  API efficiency       provider calls per journey and per alert-state change, vs fixed 2-hour polling
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Iterable, Mapping, Sequence

USEFUL_ALERT_MIN = 60.0


def journey_record(doc: Mapping) -> dict:
    """Reduce one replay document to the fields the metrics need (truth joined here, post-replay)."""
    tr = doc["summary"]["transitions"]
    alerts = [x for x in tr if x["type"] == "alert"]
    seq = [x["type"] for x in tr if x["type"] in ("alert", "all_clear")]
    flip = any(seq[i:i + 3] == ["alert", "all_clear", "alert"] for i in range(len(seq)))
    first = alerts[0]["minutes_before_connection"] if alerts else None
    return {
        "replay_id": doc["replay_id"],
        "pair_id": doc["journey"]["pair_id"],
        "service_date": doc["journey"]["service_date"],
        "label_quality": doc["journey"]["label_quality"],
        "scenario": doc["scenario"]["name"],
        "seed": doc["seed"],
        "policy": doc["polling"]["policy"],
        "missed": doc["outcome"]["missed"],
        "alerted": bool(alerts),
        "n_alerts": len(alerts),
        "first_alert_min_before": first,
        "flip_flop": flip,
        "api_calls": doc["summary"]["api_calls"]["total"],
        "state_changes": doc["summary"]["alert_state_changes"],
    }


def _rate(num: int, den: int) -> float | None:
    return None if den == 0 else num / den


def seed_metrics(recs: Sequence[Mapping]) -> dict:
    recs = [r for r in recs if r["missed"] is not None]
    missed = [r for r in recs if r["missed"]]
    alerted = [r for r in recs if r["alerted"]]
    leads = [r["first_alert_min_before"] for r in missed if r["first_alert_min_before"] is not None]
    undetected = [r for r in missed
                  if r["first_alert_min_before"] is None or r["first_alert_min_before"] < USEFUL_ALERT_MIN]
    calls = sum(r["api_calls"] for r in recs)
    changes = sum(r["state_changes"] for r in recs)
    return {
        "n_journeys": len(recs),
        "n_missed": len(missed),
        "n_alerted": len(alerted),
        "lead_time_median_min": median(leads) if leads else None,
        "missed_disruption_rate": _rate(len(undetected), len(missed)),
        "false_alert_rate": _rate(sum(1 for r in alerted if not r["missed"]), len(alerted)),
        "alerts_per_journey": _rate(sum(r["n_alerts"] for r in recs), len(recs)),
        "flip_flop_share": _rate(sum(1 for r in recs if r["flip_flop"]), len(recs)),
        "api_calls_per_journey": _rate(calls, len(recs)),
        "api_calls_per_state_change": _rate(calls, changes),
    }


def _summ(vals: Iterable[float | None]) -> dict:
    v = [x for x in vals if x is not None]
    if not v:
        return {"median": None, "min": None, "max": None, "n_seeds": 0}
    return {"median": median(v), "min": min(v), "max": max(v), "n_seeds": len(v)}


TARGETS = {  # V4 starting targets, for display next to results
    "lead_time_median_min": {"op": ">=", "value": 120},
    "missed_disruption_rate": {"op": "<=", "value": 0.30},
    "false_alert_rate": {"op": "<=", "value": 0.40},
    "alerts_per_journey": {"op": "<=", "value": 1.5},
    "flip_flop_share": {"op": "<", "value": 0.05},
}


def aggregate(records: Sequence[Mapping]) -> dict:
    """{policy: {scenario: {label_quality: {metric: {median,min,max,n_seeds}, per_seed: [...]}}}}"""
    groups: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    for r in records:
        groups[r["policy"]][r["scenario"]][r["label_quality"]][r["seed"]].append(r)
    out: dict = {}
    for pol, by_sc in groups.items():
        for sc, by_lq in by_sc.items():
            for lq, by_seed in by_lq.items():
                per_seed = {seed: seed_metrics(rs) for seed, rs in sorted(by_seed.items())}
                keys = next(iter(per_seed.values())).keys()
                out.setdefault(pol, {}).setdefault(sc, {})[lq] = {
                    "metrics": {k: _summ(m[k] for m in per_seed.values()) for k in keys},
                    "per_seed": per_seed,
                }
    return out
