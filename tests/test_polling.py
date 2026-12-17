from datetime import datetime, timedelta, timezone

import pytest

from fare import polling as P

NOW = datetime(2026, 1, 4, 20, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("delta,interval,deadline", [
    (721, None, None), (720, 120, 180), (181, 120, 180), (180, 45, 60), (61, 45, 60), (60, 15, 20),
    (5, 15, 20), (0, None, None), (-30, None, None)])
def test_a4_table(delta, interval, deadline):
    assert P.base_interval(delta) == interval
    assert P.hard_deadline(delta) == deadline


def test_halving_rule_and_floor():
    assert P.effective_interval(300, p=0.5) == 60
    assert P.effective_interval(300, band="medium") == 60
    assert P.effective_interval(300, p=0.9) == 120
    assert P.effective_interval(300, p=0.2) == 120
    assert P.effective_interval(30, p=0.5) == 15       # never below 15


def test_freshness_uses_hard_deadline():
    assert P.is_fresh(60, 120) and not P.is_fresh(61, 120)
    assert P.is_fresh(20, 30) and not P.is_fresh(21, 30)
    assert not P.is_fresh(None, 30)


def test_priority_bounded_and_ordered():
    lo = P.priority(720, 0.0, None, 0)
    hi = P.priority(10, 0.99, None, 10_000)
    assert lo >= 1 and hi <= 1 + 4 + 2 + 4
    # near-certain miss no longer starves (V4 p(1-p) bug)
    assert P.priority(30, 0.99, None, 10) > P.priority(30, 0.5, None, 10)
    assert P.priority(15, 0.7, None, 10) > P.priority(600, 0.7, None, 10)
    assert P.priority(60, None, "high", 0, band_only=True) > P.priority(60, None, "low", 0, band_only=True)


def _tr(key, delta, last_poll_min_ago=None, age=None, p=None):
    lp = None if last_poll_min_ago is None else NOW - timedelta(minutes=last_poll_min_ago)
    return P.TrainPollState(key, delta, p=p, last_poll=lp, reading_age_min=age)


def test_overdue_served_first_then_due_by_priority_within_budget():
    trains = [_tr("far_due", 600, 130, age=10), _tr("near_due", 50, 15, age=5),
              _tr("overdue", 100, 15, age=90), _tr("not_due", 300, 30, age=10)]
    plan = P.plan_tick(NOW, trains, "a4", tick_budget=1)
    assert plan.keys == ["overdue", "near_due"]
    assert plan.skipped_budget == ["far_due"]
    assert {d.key: d.reason for d in plan.polls}["overdue"] == "overdue"


def test_hard_budget_stops_every_call():
    trains = [_tr("a", 50, 15, age=90), _tr("b", 50, 15, age=90)]
    assert P.plan_tick(NOW, trains, "a4", hard_budget=1).keys.__len__() == 1


def test_past_connection_and_beyond_12h_not_polled():
    assert P.plan_tick(NOW, [_tr("a", 0), _tr("b", 800)], "a4").keys == []


def test_free_tier_only_under_3h_and_fixed_120():
    trains = [_tr("a", 500), _tr("b", 170)]
    assert P.plan_tick(NOW, trains, "free_tier").keys == ["b"]
    fixed = [_tr("a", 500, 100), _tr("b", 170, 120)]
    assert P.plan_tick(NOW, fixed, "fixed_120").keys == ["b"]
