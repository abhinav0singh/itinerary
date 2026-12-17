"""Alert state machine tests: every transition, hysteresis, the stale guard, the
three-alert cap, all-clear, no alert before confirmation, and the A3 evidence rule."""

from datetime import datetime, timedelta, timezone

import pytest

from fare import alerts as A
from fare.alerts import AlertConfig, AlertState, Observation, close, confirm, initial_state, step
from fare.evidence import EvidenceBasis

T0 = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.isoformat()


class Feed:
    """Generates live observations whose leg-1 report time advances each call."""

    def __init__(self, start=T0, step_min=20):
        self.t = start
        self.step = timedelta(minutes=step_min)

    def live(self, p=None, band=None, level="probability", fresh=True, advance=True, fc="f1"):
        if advance:
            self.t = self.t + self.step
        basis = EvidenceBasis((iso(self.t), None), fc, None)
        return Observation(self.t, p, band, level, "live", basis, fresh, "fare-v1")


def fc_obs(t, fc_hash, p=None, band=None, level="probability", fresh=True):
    return Observation(t, p, band, level, "forecast", EvidenceBasis((None, None), fc_hash, None), fresh, "fare-v1")


def run(state, *obs, cfg=AlertConfig()):
    all_actions = []
    for o in obs:
        state, acts = step(state, o, cfg)
        all_actions.extend(acts)
    return state, all_actions


def types(actions):
    return [a.type for a in actions]


def watching():
    return initial_state(confirmed=True, sub_id="sub_test")


# ---------------------------------------------------------------- confirmation


def test_pending_never_alerts_and_confirm_moves_to_watching():
    s = initial_state(confirmed=False, sub_id="sub_x")
    f = Feed()
    s, acts = run(s, f.live(0.95), f.live(0.95), f.live(0.95))
    assert s.state == A.PENDING
    assert not any(a.sends_email for a in acts)
    assert set(types(acts)) == {"not_confirmed"}
    s, acts = confirm(s)
    assert s.state == A.WATCHING and acts[0].transition == "pending->watching"
    # confirm is idempotent
    s2, acts2 = confirm(s)
    assert s2 == s and acts2 == []


# ---------------------------------------------------------------- happy path


def test_watching_elevated_alerted_cleared_cycle():
    f = Feed()
    s = watching()
    s, acts = run(s, f.live(0.55))
    assert s.state == A.ELEVATED and acts[0].transition == "watching->elevated"
    s, acts = run(s, f.live(0.65))
    assert s.state == A.ELEVATED  # first escalating reading
    s, acts = run(s, f.live(0.66))
    assert s.state == A.ALERTED
    alert = [a for a in acts if a.type == "alert"][0]
    assert alert.transition == "elevated->alerted" and alert.alert_id.startswith("al_")
    assert s.alerts_sent == 1
    s, acts = run(s, f.live(0.25))
    assert s.state == A.ALERTED
    s, acts = run(s, f.live(0.2))
    assert s.state == A.CLEARED
    assert types(acts) == ["all_clear"]
    s, acts = run(s, f.live(0.52))
    assert s.state == A.ELEVATED and acts[0].transition == "cleared->elevated"


def test_watching_entry_reading_counts_toward_escalation():
    f = Feed()
    s, _ = run(watching(), f.live(0.62))
    assert s.state == A.ELEVATED and len(s.esc) == 1
    s, acts = run(s, f.live(0.61))
    assert s.state == A.ALERTED


def test_single_strong_fresh_live_reading_alerts_immediately():
    f = Feed()
    s, acts = run(watching(), f.live(0.85))
    assert s.state == A.ALERTED
    assert [a.transition for a in acts] == ["watching->elevated", "elevated->alerted"]


def test_strong_reading_that_is_stale_does_not_alert():
    f = Feed()
    s, acts = run(watching(), f.live(0.9, fresh=False))
    assert s.state == A.WATCHING and types(acts) == ["stale_hold"]


# ---------------------------------------------------------------- hysteresis


def test_elevated_hysteresis_and_deelevation():
    f = Feed()
    s, _ = run(watching(), f.live(0.55))
    s, acts = run(s, f.live(0.45))  # between 0.4 and 0.6: hold
    assert s.state == A.ELEVATED and acts[0].reason == "hysteresis"
    s, acts = run(s, f.live(0.39))
    assert s.state == A.WATCHING and acts[0].transition == "elevated->watching"


def test_escalation_streak_resets_on_non_escalating_reading():
    f = Feed()
    s, _ = run(watching(), f.live(0.62))
    s, _ = run(s, f.live(0.5))  # resets
    assert s.esc == ()
    s, _ = run(s, f.live(0.62))
    assert s.state == A.ELEVATED
    s, _ = run(s, f.live(0.63))
    assert s.state == A.ALERTED


def test_watching_holds_below_elevation():
    f = Feed()
    s, acts = run(watching(), f.live(0.49))
    assert s.state == A.WATCHING and acts[0].reason == "watching_holds"


def test_clear_streak_resets():
    f = Feed()
    s, _ = run(watching(), f.live(0.85))
    s, _ = run(s, f.live(0.2), f.live(0.35), f.live(0.2))
    assert s.state == A.ALERTED
    s, _ = run(s, f.live(0.1))
    assert s.state == A.CLEARED


# ---------------------------------------------------------------- A3 evidence


def test_unchanged_cache_over_many_ticks_causes_no_transition():
    f = Feed()
    s, _ = run(watching(), f.live(0.62))
    same = f.live(0.62)
    s, _ = run(s, same)
    v = s.version
    # re-evaluate the same cached inputs 50 times, even with a higher p
    for _ in range(50):
        again = Observation(same.t + timedelta(minutes=15), 0.99, None, "probability", "live", same.basis, True, "fare-v1")
        s, acts = step(s, again)
        assert types(acts) == ["no_new_evidence"]
    assert s.version == v


def test_model_version_change_alone_is_not_new_evidence():
    f = Feed()
    o = f.live(0.55)
    s, _ = run(watching(), o)
    o2 = Observation(o.t, 0.99, None, "probability", "live", o.basis, True, "fare-v2")
    s2, acts = step(s, o2)
    assert types(acts) == ["no_new_evidence"] and s2 == s


def test_new_forecast_fetch_with_identical_values_is_not_new_evidence():
    s = watching()
    s, _ = run(s, fc_obs(T0, "hashA", 0.7))
    assert s.state == A.ELEVATED
    s2, acts = step(s, fc_obs(T0 + timedelta(hours=3), "hashA", 0.7))
    assert types(acts) == ["no_new_evidence"]
    s3, acts = step(s2, fc_obs(T0 + timedelta(hours=6), "hashB", 0.7))
    assert s3.state == A.ALERTED


def test_forecast_horizon_needs_two_distinct_issues_and_never_single_strong():
    s, acts = run(watching(), fc_obs(T0, "h1", 0.95))
    assert s.state == A.ELEVATED  # 0.95 from a forecast is not a single-reading alert
    s, _ = run(s, fc_obs(T0 + timedelta(hours=3), "h2", 0.95))
    assert s.state == A.ALERTED


def test_live_escalation_needs_15_minutes_between_report_times():
    f = Feed(step_min=5)
    s, _ = run(watching(), f.live(0.62))
    s, acts = run(s, f.live(0.62))  # only 5 min apart
    assert s.state == A.ELEVATED
    s, _ = run(s, f.live(0.62))  # 10 min span
    assert s.state == A.ELEVATED
    s, _ = run(s, f.live(0.62))  # 15 min span
    assert s.state == A.ALERTED


def test_new_forecast_counts_as_new_evidence_at_live_horizon_but_same_report_time_is_not_distinct():
    f = Feed()
    o1 = f.live(0.62, fc="fA")
    s, _ = run(watching(), o1)
    # same live report, new forecast: new evidence, but not a distinct live observation
    o2 = Observation(o1.t + timedelta(minutes=30), 0.62, None, "probability", "live",
                     EvidenceBasis(o1.basis.live_report_times, "fB", None), True, "fare-v1")
    s, acts = step(s, o2)
    assert types(acts) != ["no_new_evidence"]
    assert s.state == A.ELEVATED and len(s.esc) == 1


def test_leg_losing_reading_is_not_new_evidence():
    f = Feed()
    o1 = f.live(0.55)
    s, _ = run(watching(), o1)
    o2 = Observation(o1.t, 0.9, None, "probability", "live", EvidenceBasis((None, None), "f1", None), True, "fare-v1")
    _, acts = step(s, o2)
    assert types(acts) == ["no_new_evidence"]


# ---------------------------------------------------------------- stale guard


def test_stale_data_moves_nothing_up_or_down():
    f = Feed()
    s, _ = run(watching(), f.live(0.85))
    assert s.state == A.ALERTED
    s2, acts = run(s, f.live(0.05, fresh=False), f.live(0.05, fresh=False))
    assert s2.state == A.ALERTED and set(types(acts)) == {"stale_hold"}


# ---------------------------------------------------------------- caps and spacing


def test_three_alert_cap_and_60_min_spacing():
    f = Feed(step_min=20)
    s = watching()
    sent = 0
    for _ in range(12):
        s, acts = run(s, f.live(0.9))
        sent += sum(1 for a in acts if a.type == "alert")
        s, acts = run(s, f.live(0.1), f.live(0.1))  # clear
        sent += sum(1 for a in acts if a.type == "alert")
    assert sent == 3
    assert s.alerts_sent == 3


def test_rate_limited_escalation_stays_elevated_then_alerts_after_spacing():
    f = Feed(step_min=10)
    s, _ = run(watching(), f.live(0.9))  # alert at +10
    s, _ = run(s, f.live(0.1), f.live(0.1))  # cleared at +30
    assert s.state == A.CLEARED
    s, acts = run(s, f.live(0.9))  # +40: within 60 min
    assert s.state == A.ELEVATED and "rate_limited" in types(acts)
    s, acts = run(s, f.live(0.9), f.live(0.9))  # +50, +60 -> 50 min after first alert? +70 ok
    s, acts = run(s, f.live(0.9))
    assert s.state == A.ALERTED and s.alerts_sent == 2


def test_cap_reached_moves_to_alerted_silently():
    cfg = AlertConfig(max_alerts=1)
    f = Feed(step_min=40)
    s, _ = run(watching(), f.live(0.9), cfg=cfg)
    s, _ = run(s, f.live(0.1), f.live(0.1), cfg=cfg)
    s, acts = run(s, f.live(0.9), cfg=cfg)
    assert s.state == A.ALERTED and "suppressed_cap" in types(acts)
    assert not any(a.type == "alert" for a in acts)


def test_realert_only_when_p_rises_by_015():
    f = Feed(step_min=40)
    s, _ = run(watching(), f.live(0.62), f.live(0.62))
    assert s.state == A.ALERTED and s.last_alert_p == pytest.approx(0.62)
    s, acts = run(s, f.live(0.7))
    assert not any(a.type == "alert" for a in acts)
    s, acts = run(s, f.live(0.78))
    re = [a for a in acts if a.type == "alert"]
    assert re and re[0].transition == "alerted->alerted" and s.alerts_sent == 2


# ---------------------------------------------------------------- bands and facts


def test_band_only_high_twice_alerts_low_twice_clears_medium_holds():
    f = Feed()
    s, _ = run(watching(), f.live(band="high", level="band"))
    assert s.state == A.ELEVATED
    s, acts = run(s, f.live(band="medium", level="band"))
    assert s.state == A.ELEVATED and acts[0].reason == "medium_band_holds" and len(s.esc) == 1
    s, _ = run(s, f.live(band="high", level="band"))
    assert s.state == A.ALERTED and s.last_alert_p is None
    s, _ = run(s, f.live(band="low", level="band"), f.live(band="medium", level="band"))
    assert s.state == A.ALERTED
    s, acts = run(s, f.live(band="low", level="band"))
    assert s.state == A.CLEARED


def test_band_high_is_never_a_single_strong_reading():
    f = Feed()
    s, _ = run(watching(), f.live(band="high", level="band"))
    assert s.state == A.ELEVATED


def test_facts_only_and_kind_none_never_move():
    f = Feed()
    s, acts = run(watching(), f.live(p=0.99, level="facts"))
    assert s.state == A.WATCHING and types(acts) == ["no_signal"]
    o = Observation(T0, 0.99, None, "probability", "none", EvidenceBasis((None,), "zz", None), True, "v")
    s, acts = step(s, o)
    assert s.state == A.WATCHING and types(acts) == ["no_signal"]


# ---------------------------------------------------------------- close, ids, serialisation


@pytest.mark.parametrize("from_state", [A.PENDING, A.WATCHING, A.ELEVATED, A.ALERTED, A.CLEARED])
@pytest.mark.parametrize("reason", ["journey_ended", "cancelled", "unsubscribed", "expired"])
def test_close_from_any_state(from_state, reason):
    s = AlertState(sub_id="s", state=from_state)
    s2, acts = close(s, T0, reason)
    assert s2.state == A.CLOSED and s2.closed_reason == reason
    assert acts[0].transition == f"{from_state}->closed"
    s3, acts3 = step(s2, Feed().live(0.99))
    assert s3 == s2 and not any(a.sends_email for a in acts3)
    assert close(s2)[1] == []


def test_alert_id_is_deterministic_and_differs_by_sub():
    f1, f2 = Feed(), Feed()
    a1 = [a for a in run(initial_state(True, "s1"), f1.live(0.9))[1] if a.type == "alert"][0]
    a1b = [a for a in run(initial_state(True, "s1"), f2.live(0.9))[1] if a.type == "alert"][0]
    a2 = [a for a in run(initial_state(True, "s2"), Feed().live(0.9))[1] if a.type == "alert"][0]
    assert a1.alert_id == a1b.alert_id != a2.alert_id


def test_state_roundtrip_and_version_bumps_only_on_change():
    f = Feed()
    s, _ = run(watching(), f.live(0.62))
    d = s.to_dict()
    assert AlertState.from_dict(d) == s
    import json
    json.dumps(d)
    v = s.version
    s2, _ = step(s, Observation(f.t, 0.62, None, "probability", "live", s.last_basis, True, "fare-v1"))
    assert s2.version == v


def test_decimal_inputs_from_dynamodb_roundtrip():
    from decimal import Decimal
    f = Feed()
    s, _ = run(watching(), f.live(0.85))
    d = s.to_dict()
    d["last_alert_p"] = Decimal("0.85")
    d["version"] = Decimal(d["version"])
    s2 = AlertState.from_dict(d)
    assert s2.last_alert_p == pytest.approx(0.85) and isinstance(s2.version, int)


def test_horizon_is_delta_to_connection():
    from fare.ladder import horizon
    c = T0 + timedelta(hours=30)
    assert horizon(c - timedelta(minutes=720), c) == "H0"
    assert horizon(c - timedelta(minutes=721), c) == "H1"
    assert horizon(c - timedelta(hours=72), c) == "H1"
    assert horizon(c - timedelta(hours=73), c) == "H3"
