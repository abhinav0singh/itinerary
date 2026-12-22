"""Per-journey attribution of undetected disruptions (post-replay join; FM-ARI stage 2).

  python -m eval.ari.attribution --run <experiment dir> --out <json> [--journeys <jsonl.gz>]

Each record carries the original outcome fields (from journey_record) and the observer
summary ``attr`` computed without outcomes. Here the two are joined. For every disrupted
journey and seed the first stage of the escalation chain that never happened is the
"binding stage" (the stages are cumulative, so exactly one applies):

  detected   alert >= 60 min before scheduled leg-2 departure
  late       alert, but < 60 min before
  S1_no_signal        no tick (>= 60 min before) with a band/probability on live or forecast kind
  S2_never_high       signal, but band never High
  S3_high_not_qualifying  High seen, but never on a fresh, new, live observation
  S4_single_qualifying    qualifying High seen, escalation streak never reached 2
  S5_streak_not_sent      streak reached 2 yet no alert (15-min span, rate limit, cap)

Overlapping flags (independent of the chain) are counted alongside: never any fresh
live reading, leg-1 never fresh, leg-2 never fresh, model never used live data.
Raw blocker counts are reported but are not causal evidence on their own.
"""
from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from eval.alert_metrics import USEFUL_ALERT_MIN

STAGES = ("detected", "late", "S1_no_signal", "S2_never_high", "S3_high_not_qualifying",
          "S4_single_qualifying", "S5_streak_not_sent")


def stage(r: dict) -> str:
    f = r["first_alert_min_before"]
    if f is not None:
        return "detected" if f >= USEFUL_ALERT_MIN else "late"
    c = r["attr"]["counts"]
    if not c.get("signal"):
        return "S1_no_signal"
    if not c.get("high"):
        return "S2_never_high"
    if not c.get("high_live_fresh_new"):
        return "S3_high_not_qualifying"
    if r["attr"]["max_esc"] < 2:
        return "S4_single_qualifying"
    return "S5_streak_not_sent"


def flags(r: dict) -> list[str]:
    c = r["attr"]["counts"]
    out = []
    if not c.get("live_fresh"):
        out.append("never_fresh_live_obs")
    if not c.get("leg1_fresh"):
        out.append("leg1_never_fresh")
    if not c.get("leg2_fresh"):
        out.append("leg2_never_fresh")
    if not c.get("used_live"):
        out.append("model_never_used_live")
    return out


def analyse(records: list[dict]) -> dict:
    cells = defaultdict(list)
    for r in records:
        if r["missed"] is None or "attr" not in r:
            continue
        cells[(r["policy"], r["scenario"], r["seed"])].append(r)
    per = defaultdict(dict)
    for (pol, sc, seed), rs in sorted(cells.items()):
        dis = [r for r in rs if r["missed"]]
        ok = [r for r in rs if not r["missed"]]
        st = Counter(stage(r) for r in dis)
        never = [r for r in dis if r["first_alert_min_before"] is None]
        fl = Counter(f for r in never for f in flags(r))
        blk = Counter()
        for r in never:
            blk.update(r["attr"]["blockers"])
        per[f"{pol}/{sc}"][str(seed)] = {
            "n_disrupted": len(dis), "stages": {s: st.get(s, 0) for s in STAGES},
            "never_alerted_flags": dict(fl),
            "never_alerted_blocker_ticks": dict(blk),
            # how many journeys would have a qualifying High under each stage, split by outcome:
            # a rough guide to the false-alert cost of relaxing that stage, not a prediction
            "qualifying_high_seen": {"disrupted": sum(1 for r in dis if r["attr"]["counts"].get("high_live_fresh_new")),
                                     "connected": sum(1 for r in ok if r["attr"]["counts"].get("high_live_fresh_new"))},
            "high_seen": {"disrupted": sum(1 for r in dis if r["attr"]["counts"].get("high")),
                          "connected": sum(1 for r in ok if r["attr"]["counts"].get("high"))},
        }
    summary = {}
    for cell, seeds in per.items():
        summary[cell] = {"stages_median": {s: median(v["stages"][s] for v in seeds.values()) for s in STAGES},
                         "flags_median": {f: median(v["never_alerted_flags"].get(f, 0) for v in seeds.values())
                                          for f in ("never_fresh_live_obs", "leg1_never_fresh",
                                                    "leg2_never_fresh", "model_never_used_live")},
                         "qualifying_high_seen_median": {k: median(v["qualifying_high_seen"][k] for v in seeds.values())
                                                         for k in ("disrupted", "connected")},
                         "high_seen_median": {k: median(v["high_seen"][k] for v in seeds.values())
                                              for k in ("disrupted", "connected")}}
    return {"per_seed": per, "summary": summary}


def journey_table(records: list[dict]):
    """One row per disrupted journey x policy x scenario x seed (for the per-journey file)."""
    for r in records:
        if r["missed"] and "attr" in r:
            yield {"pair_id": r["pair_id"], "service_date": r["service_date"], "policy": r["policy"],
                   "scenario": r["scenario"], "seed": r["seed"], "variant": r.get("variant"),
                   "stage": stage(r), "flags": flags(r), "first_alert_min_before": r["first_alert_min_before"],
                   "first_min_before": r["attr"]["first_min_before"], "max_esc": r["attr"]["max_esc"],
                   "counts": r["attr"]["counts"], "rejections": r["attr"]["rejections"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--journeys")
    a = ap.parse_args(argv)
    with gzip.open(Path(a.run) / "records.jsonl.gz", "rt") as f:
        recs = [json.loads(x) for x in f]
    res = analyse(recs)
    res["run"] = str(a.run)
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True))
    if a.journeys:
        with gzip.open(a.journeys, "wt") as f:
            for row in journey_table(recs):
                f.write(json.dumps(row, sort_keys=True) + "\n")
    print(json.dumps(res["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
