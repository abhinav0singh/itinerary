"""Summaries: cutoff boundary, never vs late split, paired comparison mechanics (synthetic)."""
import pytest

from eval.alert_metrics import seed_metrics
from eval.ari.summarize import _undetected_split, paired, per_cell


def _r(pair, d, seed, missed, first, pol="a4", sc="base"):
    return {"pair_id": pair, "service_date": d, "seed": seed, "policy": pol, "scenario": sc,
            "label_quality": "exact", "missed": missed, "alerted": first is not None,
            "n_alerts": int(first is not None), "first_alert_min_before": first, "flip_flop": False,
            "api_calls": 10, "state_changes": 1, "replay_id": "x"}


def test_exactly_60_minutes_counts_as_detected_and_59_9_does_not():
    recs = [_r("a", "2026-01-01", 1, True, 60.0), _r("b", "2026-01-01", 1, True, 59.9),
            _r("c", "2026-01-01", 1, True, None)]
    assert seed_metrics(recs)["missed_disruption_rate"] == pytest.approx(2 / 3)
    assert _undetected_split(recs) == {"n_missed": 3, "never_alerted": 1, "late_alerted": 1, "detected": 1}


def test_per_cell_drops_unlabelled_journeys():
    recs = [_r("a", "2026-01-01", 1, True, 100.0), _r("z", "2026-01-01", 1, None, None)]
    cell = per_cell(recs)["a4"]["base"]["exact"]["per_seed"]["1"]
    assert cell["n_journeys"] == 1


def test_paired_counts_recoveries_and_is_deterministic():
    ref = [_r(p, f"2026-01-0{i % 3 + 1}", s, True, None) for i, p in enumerate("abcdef") for s in (1, 2)]
    cand = [_r(p, f"2026-01-0{i % 3 + 1}", s, True, 120.0 if p in "ab" else None)
            for i, p in enumerate("abcdef") for s in (1, 2)]
    x = paired(ref, cand, "a4", "base", n_boot=200)
    assert x["journeys_detection_up"] == 2 and x["journeys_detection_down"] == 0
    assert x["diff_cand_minus_ref"] == pytest.approx(-2 / 6)
    assert x == paired(ref, cand, "a4", "base", n_boot=200)


def test_paired_refuses_mismatched_labels():
    ref = [_r("a", "2026-01-01", 1, True, None)]
    cand = [_r("a", "2026-01-01", 1, False, None)]
    with pytest.raises(ValueError):
        paired(ref, cand, "a4", "base", n_boot=10)
