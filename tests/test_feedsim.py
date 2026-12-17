from datetime import date, datetime, timedelta

import pytest

from fare.feedsim import (LatencyDist, ProviderFeed, make_scenarios, measure_missing_share, simulate_run,
                          stable_uniform)
from fare.model_api import StopEvent
from fare.timeutil import IST


def _stops(n, train="91111", start=date(2025, 12, 20)):
    t0 = datetime(2025, 12, 20, 20, 0, tzinfo=IST)
    out = []
    for i in range(n):
        s = t0 + timedelta(minutes=30 * i)
        out.append(StopEvent(train, start, i + 1, f"S{i}", s, s + timedelta(minutes=2),
                             s + timedelta(minutes=10), s + timedelta(minutes=12), 10, 10, True, "x"))
    return out


def test_scenarios_match_a1_table():
    sc = make_scenarios(0.12, "measured")
    assert (sc["base"].latency.lo, sc["base"].latency.hi, sc["base"].q) == (5, 30, 0.12)
    assert (sc["slow"].latency.lo, sc["slow"].latency.hi, sc["slow"].q) == (15, 60, 0.12)
    assert sc["patchy"].latency == sc["base"].latency and sc["patchy"].q == pytest.approx(0.32)
    assert (sc["degraded"].latency.lo, sc["degraded"].latency.hi, sc["degraded"].q) == (15, 60, 0.5)
    assert "placeholder" in sc["base"].latency.label


def test_empirical_latency_replaces_base_only():
    sc = make_scenarios(0.1, "m", LatencyDist.empirical([3, 7, 9]))
    assert sc["base"].latency.kind == "empirical" and sc["patchy"].latency.kind == "empirical"
    assert sc["slow"].latency.kind == "uniform"


def test_fixed_seed_reproduces_feed_and_seeds_differ():
    st = _stops(50)
    sc = make_scenarios(0.2, "m")["base"]
    assert simulate_run(st, sc, 7) == simulate_run(st, sc, 7)
    assert simulate_run(st, sc, 7) != simulate_run(st, sc, 8)


def test_missing_share_matches_q_within_one_point_on_10000_stops():
    st = []
    for k in range(100):
        st += _stops(100, train=f"9{k:04d}")
    for q in (0.1, 0.3, 0.5):
        sc = make_scenarios(q, "m")["base"]
        ev = simulate_run(st, sc, 42)
        stop_missing = {(e.train_number, e.seq) for e in ev if not e.reported}
        assert abs(len(stop_missing) / len(st) - q) <= 0.01


def test_latency_within_bounds_and_report_after_event():
    for name in ("base", "slow", "degraded"):
        sc = make_scenarios(0.0 if name != "degraded" else 0.5, "m")[name]
        for e in simulate_run(_stops(200), sc, 3):
            if e.reported:
                assert sc.latency.lo <= e.latency_min <= sc.latency.hi
                assert e.provider_report_time == e.event_time + timedelta(minutes=e.latency_min)


def test_provider_feed_never_returns_future_reports():
    ev = simulate_run(_stops(30), make_scenarios(0.2, "m")["slow"], 5)
    feed = ProviderFeed(ev)
    t = datetime(2025, 12, 20, 19, 0, tzinfo=IST)
    while t < datetime(2025, 12, 21, 12, 0, tzinfo=IST):
        for e in feed.visible(t):
            assert e.provider_report_time <= t
        lat = feed.latest(t)
        if lat is not None:
            assert lat.provider_report_time <= t
        t += timedelta(minutes=15)


def test_measure_missing_share_uses_reported_flag_only():
    rows = _stops(10)
    rows = [StopEvent(**{**r.__dict__, "reported": i % 4 != 0}) for i, r in enumerate(rows)]
    rows.append(StopEvent(**{**rows[0].__dict__, "seq": 99, "reported": None}))
    q, n = measure_missing_share(rows)
    assert n == 10 and q == pytest.approx(0.3)


def test_stable_uniform_range():
    xs = [stable_uniform(1, i) for i in range(1000)]
    assert all(0 <= x < 1 for x in xs) and 0.4 < sum(xs) / len(xs) < 0.6
