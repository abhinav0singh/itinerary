"""Diagnostic instrumentation: non-interference, determinism, no outcomes, no score leakage,
blocker consistency, model-independent identity, and characterisation of existing behaviour."""
import json
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from fare import synthetic as S
from fare.alerts import AlertConfig, Observation, initial_state, step
from fare.diagnostics import (NOT_NEW, NO_SIGNAL, SPAN_SHORT, STALE, STREAK_SHORT, ListObserver,
                              independent_blockers, journey_key)
from fare.evidence import EvidenceBasis
from fare.feedsim import FeedEvent, ProviderFeed, make_scenarios
from fare.model_api import LegRange, RiskOutput
from fare.reference_model import ReferenceModel
from fare.replay import ReplayConfig, run_replay
from fare.replay_view import to_replay_response
from fare.timeutil import IST, UTC

SC = make_scenarios(0.1, "test q")
CASES = [(S.MISSED_LEG1, S.MISSED_LEG2, date(2026, 1, 5)), (S.HELD_LEG1, S.HELD_LEG2, date(2026, 1, 6))]
MODELS = [ReferenceModel(), ReferenceModel(ladder="band")]


def _runs():
    for l1, l2, d in CASES:
        j, a, b, h = S.synthetic_journey(d, l1, l2)
        for m in MODELS:
            for sc in ("base", "degraded"):
                for pol in ("a4", "fixed_120"):
                    for seed in (101, 404):
                        yield j, a, b, h, m, ReplayConfig(SC[sc], seed, policy=pol)


def test_observer_does_not_change_replay_documents_or_alert_ids():
    n = 0
    for j, a, b, h, m, cfg in _runs():
        plain = run_replay(j, a, b, h, m, cfg, S.synthetic_forecast())
        obs = ListObserver()
        seen = run_replay(j, a, b, h, m, cfg, S.synthetic_forecast(), observer=obs)
        assert json.dumps(plain, sort_keys=True) == json.dumps(seen, sort_keys=True)
        assert obs.ticks, "observer received no ticks"
        ids = [t.alert_id for t in obs.ticks if t.alert_id]
        assert ids == [x["alert_id"] for x in plain["summary"]["transitions"] if x["type"] == "alert"]
        n += 1
    assert n == 32


def test_diagnostics_are_deterministic():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2)
    cfg = ReplayConfig(SC["patchy"], 202)
    outs = []
    for _ in range(2):
        o = ListObserver()
        run_replay(j, a, b, h, ReferenceModel(ladder="band"), cfg, S.synthetic_forecast(), observer=o)
        outs.append(json.dumps([t.to_json() for t in o.ticks], sort_keys=True))
    assert outs[0] == outs[1]


def test_no_outcome_fields_and_only_pre_connection_ticks():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2)
    o = ListObserver()
    run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101), S.synthetic_forecast(), observer=o)
    blob = json.dumps([t.to_json() for t in o.ticks])
    for k in ("missed", "outcome", "margin", "act_arr", "act_dep"):
        assert f'"{k}"' not in blob
    assert all(t.delta_to_connection_min > 0 for t in o.ticks)


def test_time_names_are_ordered():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2)
    o = ListObserver()
    run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["slow"], 101), S.synthetic_forecast(), observer=o)
    seen = 0
    for t in o.ticks:
        for lg in t.legs:
            if lg.receipt_time:
                ev, rep, av, rec = (datetime.fromisoformat(x) for x in
                                    (lg.event_time, lg.provider_report_time, lg.availability_time, lg.receipt_time))
                assert ev <= rep == av <= rec <= datetime.fromisoformat(t.t)
                seen += 1
    assert seen


def test_internal_score_never_reaches_public_outputs():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2)
    doc = run_replay(j, a, b, h, ReferenceModel(ladder="band"), ReplayConfig(SC["base"], 101), S.synthetic_forecast())
    resp = json.dumps(to_replay_response(doc))
    assert "p_internal" not in resp and "inputs_used" not in resp
    out = RiskOutput("H0", True, False, "band", None, "high", (LegRange(0, 0, 0),) * 2, "v", p_internal=0.9,
                     inputs_used=("leg1_live",))
    assert "p_internal" not in out.to_json() and "inputs_used" not in out.to_json()


def test_journey_key_is_model_independent():
    j, *_ = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2)
    j2 = replace(j, label_quality=j.label_quality)
    assert journey_key(j) == journey_key(j2)
    ka = {t.journey_key for m in MODELS for t in _observe(j, m)}
    assert len(ka) == 1


def _observe(j, m):
    _, a, b, h = S.synthetic_journey(j.service_date, S.MISSED_LEG1, S.MISSED_LEG2)
    o = ListObserver()
    run_replay(j, a, b, h, m, ReplayConfig(SC["base"], 101), S.synthetic_forecast(), observer=o)
    return o.ticks


# ------------------------------------------------------------- blockers vs actual rejection


def test_blockers_agree_with_the_state_machine_on_every_tick():
    for j, a, b, h, m, cfg in _runs():
        o = ListObserver()
        run_replay(j, a, b, h, m, cfg, S.synthetic_forecast(), observer=o)
        for t in o.ticks:
            if t.alert_id:
                assert not {NOT_NEW, STALE, NO_SIGNAL} & set(t.blockers)
            if t.actual_rejection == "no_new_evidence":
                assert NOT_NEW in t.blockers
            if t.actual_rejection == "stale_hold":
                assert STALE in t.blockers
            if t.actual_rejection and t.actual_rejection.startswith("no_signal"):
                assert NO_SIGNAL in t.blockers


def _obs(t, band, rep, fresh=True):
    return Observation(t=t, p=None, band=band, evidence_level="band", kind="live",
                       basis=EvidenceBasis((rep, None)), fresh=fresh, model_version="m")


def test_overlapping_blockers_are_all_reported():
    t0 = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    s = initial_state(confirmed=True)
    s, _ = step(s, _obs(t0, "high", t0.isoformat()))                   # elevated, streak 1
    stale_short = _obs(t0 + timedelta(minutes=15), "high", (t0 + timedelta(minutes=5)).isoformat(), fresh=False)
    b = independent_blockers(s, stale_short, AlertConfig())
    assert STALE in b and SPAN_SHORT in b                               # both hold at once
    _, acts = step(s, stale_short)
    assert acts[0].type == "stale_hold"                                 # the machine reports only the first


def test_single_entry_reports_streak_short():
    t0 = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    b = independent_blockers(initial_state(confirmed=True), _obs(t0, "high", t0.isoformat()), AlertConfig())
    assert STREAK_SHORT in b


# ------------------------------------------------------------- characterisation (not fixed)


def _ev(seq, rep_min, delay):
    t0 = datetime(2026, 1, 5, 8, 0, tzinfo=IST)
    return FeedEvent("90101", date(2026, 1, 4), seq, f"S{seq}", "arr", t0, t0 + timedelta(minutes=delay),
                     delay, True, 5.0, t0 + timedelta(minutes=rep_min))


def test_characterise_out_of_order_reports_existing_behaviour():
    """EXISTING behaviour, recorded for FM-ARI-02 (not changed): the provider answers the most
    advanced stop visible at tau, so an earlier stop whose report arrives late never becomes the
    held reading once a later stop is visible."""
    feed = ProviderFeed([_ev(2, rep_min=60, delay=30), _ev(3, rep_min=40, delay=50)])
    t0 = datetime(2026, 1, 5, 8, 0, tzinfo=IST)
    assert feed.latest(t0 + timedelta(minutes=45)).seq == 3
    assert feed.latest(t0 + timedelta(minutes=65)).seq == 3        # seq 2 now visible, still not returned
    assert {e.seq for e in feed.visible(t0 + timedelta(minutes=65))} == {2, 3}


def test_characterise_streak_identity_is_newest_report_across_legs():
    """EXISTING behaviour: a new leg-2 report makes a distinct streak entry even when p is unchanged."""
    t0 = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    s = initial_state(confirmed=True)
    leg1 = t0.isoformat()
    s, _ = step(s, Observation(t0, None, "high", "band", "live", EvidenceBasis((leg1, None)), True, "m"))
    s, acts = step(s, Observation(t0 + timedelta(minutes=30), None, "high", "band", "live",
                                  EvidenceBasis((leg1, (t0 + timedelta(minutes=20)).isoformat())), True, "m"))
    assert acts[0].type == "alert"
