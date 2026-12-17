import pytest

from eval.alert_metrics import aggregate, seed_metrics


def rec(missed, first=None, n=None, flip=False, calls=10, changes=2, lq="exact", seed=1, sc="base", pol="a4"):
    return {"replay_id": "x", "pair_id": "p", "service_date": "2026-01-05", "label_quality": lq, "scenario": sc,
            "seed": seed, "policy": pol, "missed": missed, "alerted": first is not None,
            "n_alerts": n if n is not None else (1 if first is not None else 0), "first_alert_min_before": first,
            "flip_flop": flip, "api_calls": calls, "state_changes": changes}


def test_seed_metrics_definitions():
    rs = [rec(True, 180), rec(True, 45), rec(True, None), rec(False, 90), rec(False, None, flip=True, n=2),
          rec(None, None)]
    m = seed_metrics(rs)
    assert m["n_journeys"] == 5 and m["n_missed"] == 3
    assert m["lead_time_median_min"] == pytest.approx((180 + 45) / 2)
    assert m["missed_disruption_rate"] == pytest.approx(2 / 3)   # 45 min and no alert
    assert m["false_alert_rate"] == pytest.approx(1 / 3)        # alerted: 180, 45, 90 -> one connected
    assert m["flip_flop_share"] == pytest.approx(1 / 5)
    assert m["api_calls_per_state_change"] == pytest.approx(50 / 10)


def test_aggregate_median_and_range_over_seeds_and_label_classes_apart():
    rs = [rec(True, 120, seed=1), rec(True, None, seed=2), rec(True, 200, seed=3), rec(True, 10, lq="approximate")]
    agg = aggregate(rs)
    ex = agg["a4"]["base"]["exact"]["metrics"]["missed_disruption_rate"]
    assert (ex["median"], ex["min"], ex["max"], ex["n_seeds"]) == (0.0, 0.0, 1.0, 3)
    assert agg["a4"]["base"]["approximate"]["metrics"]["n_journeys"]["median"] == 1
