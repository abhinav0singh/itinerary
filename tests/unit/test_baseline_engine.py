from datetime import date, datetime, timedelta, timezone

from fare.serving_api import LegQuery, LiveInput, Query
from fogcommon.engine import BaselineEngine, Manifest
from tests import fixtures as F

T = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)


def q(live=None, leg2="90202", sched=T + timedelta(hours=4)):
    return Query(T, "H0", [
        LegQuery(1, "90101", date(2026, 12, 18), None, "CNB", "arrival", sched, False, None, live),
        LegQuery(2, leg2, date(2026, 12, 19), None, "CNB", "departure", sched + timedelta(minutes=90), True, None, None),
    ], 90, 30, f"90101-{leg2}-CNB")


def eng(**kw):
    return BaselineEngine(Manifest(F.manifest(**kw)), F.baseline_model())


def test_baseline_without_live_uses_b1_and_median():
    p = eng().predict(q())
    assert p.variant == "baseline" and 0 < p.p_miss < 1 and p.legs[0].p50 == 40


def test_missing_history_is_no_prediction_not_a_guess():
    p = eng().predict(q(leg2="90505"))
    assert p.p_miss is None and p.legs[1].p50 is None and not p.pair_known


def test_fresh_live_within_12h_uses_b1_live():
    li = LiveInput(delay_min=120, age_min=10, fresh=True, station="NDLS", hrs_to_change=4.0)
    p = eng().predict(q(live=li))
    assert p.variant == "h0_live" and p.used_live and p.legs[0].p50 == 120
    assert p.p_miss > eng().predict(q()).p_miss
    # beyond 12 h the live model is not used
    p2 = eng().predict(q(live=li, sched=T + timedelta(hours=13)))
    assert p2.variant == "baseline"


def test_primary_variant_cap_comes_from_horizon_table():
    m = Manifest({**F.manifest(), "variant_caps": {"primary": "facts", "h1_sameday": "band"},
                  "evidence_levels_by_horizon": {"H0": "band", "H1": "facts", "H3": "facts"}})
    assert m.cap_for("primary", "H0") == "band"
    assert m.cap_for("primary", "H1") == "facts"
    assert m.cap_for("h1_sameday", "H0") == "band"
