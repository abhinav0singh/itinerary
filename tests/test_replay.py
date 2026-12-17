import copy
import json
import os
from dataclasses import dataclass, field
from datetime import date, timedelta

import pytest

from fare import synthetic as S
from fare.feedsim import make_scenarios
from fare.forecast_source import FunctionForecastSource, NullForecastSource
from fare.model_api import EvalContext, LegRange, RiskOutput, band_for
from fare.reference_model import ReferenceModel
from fare.replay import ReplayConfig, TestWindowLocked, run_replay, window_of
from fare.replay_view import assert_no_future, frames_until, to_replay_response
from fare.timeutil import TICK, from_iso, minutes

SC = make_scenarios(0.1, "test q")


def _missed(d=date(2026, 1, 5)):
    return S.synthetic_journey(d, S.MISSED_LEG1, S.MISSED_LEG2)


@dataclass
class SpyModel:
    """Records every context and checks the point-in-time contract as it goes."""
    p: float | None = None
    version: str = "spy-v0"
    calls: list = field(default_factory=list)

    def evaluate(self, ctx: EvalContext) -> RiskOutput:
        t = ctx.t
        for lr in ctx.live:
            if lr is not None:
                assert lr.receipt_time <= t
                if lr.provider_report_time is not None:
                    assert lr.provider_report_time <= lr.receipt_time
        if ctx.forecast is not None:
            assert ctx.forecast.fetch_time <= t
        runs = {(ctx.journey.leg1.train_number, ctx.journey.leg1.start_date),
                (ctx.journey.leg2.train_number, ctx.journey.leg2.start_date)}
        for tr in (ctx.journey.leg1.train_number, ctx.journey.leg2.train_number):
            for r in ctx.history.events(tr):
                assert r.run_key not in runs
                assert max(x for x in (r.act_arr, r.act_dep) if x) < t
        self.calls.append(ctx)
        p = self.p if self.p is not None else 0.1
        return RiskOutput("H0" if ctx.delta_min <= 720 else "H1", any(l and l.fresh for l in ctx.live),
                          ctx.forecast is not None, "probability", p, band_for(p),
                          (LegRange(0, 0, 0), LegRange(0, 0, 0)), self.version, p_internal=p)


def test_no_future_reaches_the_model():
    j, a, b, h = _missed()
    for sc in SC.values():
        spy = SpyModel()
        run_replay(j, a, b, h, spy, ReplayConfig(sc, 101), S.synthetic_forecast())
        assert spy.calls


def test_receipt_time_is_a_poll_tick_after_report():
    j, a, b, h = _missed()
    doc = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["slow"], 202), S.synthetic_forecast())
    seen = 0
    for fr in doc["frames"]:
        for f in fr["feed"]:
            r = f["reading"]
            if r:
                rec, rep = from_iso(r["receipt_time"]), from_iso(r["provider_report_time"])
                assert rec >= rep and rec.minute % 15 == 0 and rec.second == 0
                assert r["age_min"] == pytest.approx(minutes(from_iso(fr["t"]) - rep), abs=0.1)
                seen += 1
    assert seen > 0


def test_age_since_received_when_no_provider_report_time():
    j, a, b, h = _missed()
    doc = run_replay(j, a, b, h, ReferenceModel(),
                     ReplayConfig(SC["base"], 101, provider_report_time_available=False))
    readings = [f["reading"] for fr in doc["frames"] for f in fr["feed"] if f["reading"]]
    assert readings and all(r["age_basis"] == "since_received" and r["provider_report_time"] is None
                            for r in readings)


def test_replay_is_reproducible_and_seed_sensitive():
    j, a, b, h = _missed()
    d1 = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["patchy"], 303), S.synthetic_forecast())
    d2 = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["patchy"], 303), S.synthetic_forecast())
    d3 = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["patchy"], 404), S.synthetic_forecast())
    assert json.dumps(d1, sort_keys=True) == json.dumps(d2, sort_keys=True)
    assert d1["observed_events"] != d3["observed_events"]


def test_unchanged_cache_over_many_ticks_causes_no_transition():
    """A3: a fully silent feed (q=1) and a forecast that never changes -> one distinct
    observation at most, so even p=0.95 at every tick never alerts."""
    j, a, b, h = _missed()
    silent = make_scenarios(1.0, "all missing")["base"]
    const_fc = FunctionForecastSource(lambda f: {"DEL": {"night": {"fog_risk": 0.9}}})
    doc = run_replay(j, a, b, h, SpyModel(p=0.95), ReplayConfig(silent, 101), const_fc)
    types = [x["type"] for fr in doc["frames"] for x in fr["alert"]["actions"]]
    assert "alert" not in types
    assert types.count("no_new_evidence") > 50


def test_identical_forecast_refetch_is_not_new_evidence():
    j, a, b, h = _missed()
    silent = make_scenarios(1.0, "all missing")["base"]
    const_fc = FunctionForecastSource(lambda f: {"DEL": {"night": {"fog_risk": 0.9}}})
    doc = run_replay(j, a, b, h, SpyModel(p=0.95), ReplayConfig(silent, 101), const_fc)
    fc_frames = [fr for fr in doc["frames"] if fr["forecast"] and fr["model"]]
    fetches = {fr["forecast"]["fetch_time"] for fr in fc_frames}
    assert len(fetches) > 5                                   # many 3-hourly fetches...
    assert sum(fr["evidence"]["forecast_changed"] for fr in fc_frames) == 1  # ...one issue


def test_distinct_forecast_issues_can_alert_12_to_48h_out():
    j, a, b, h = _missed()
    silent = make_scenarios(1.0, "all missing")["base"]
    daily = FunctionForecastSource(lambda f: {"DEL": {"night": {"fog_risk": 0.9, "day": f.date().isoformat()}}})
    doc = run_replay(j, a, b, h, SpyModel(p=0.9), ReplayConfig(silent, 101, lead_hours=40), daily)
    alerts = [t for t in doc["summary"]["transitions"] if t["type"] == "alert"]
    assert alerts and alerts[0]["kind"] == "forecast" and alerts[0]["minutes_before_connection"] >= 12 * 60


def test_model_lane_stops_and_alerts_close_at_connection_time():
    j, a, b, h = _missed()
    doc = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101))
    after = [fr for fr in doc["frames"] if fr["phase"] == "after_connection"]
    assert after and all(fr["model"] is None and fr["alert"]["state"] == "closed" for fr in after)
    assert doc["frames"][-1]["t"] >= doc["timeline"]["connection_time"]
    assert doc["outcome"]["missed"] is True


def test_outcome_label_quality_and_mct():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 6), S.HELD_LEG1, S.HELD_LEG2)
    doc = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101))
    oc = doc["outcome"]
    assert oc["missed"] is False and oc["mct_min"] == 30
    assert oc["leg2_departure_basis"] == "recorded_departure"


def test_test_window_and_holdout_are_locked_until_freeze(monkeypatch):
    monkeypatch.delenv("FARE_UNIT_TEST_FAKE_FREEZE", raising=False)
    monkeypatch.setattr("fare.guard.freeze_tag_exists", lambda: False)
    for d in (date(2026, 1, 20), date(2026, 12, 10)):
        j, a, b, h = _missed(d)
        with pytest.raises(TestWindowLocked):
            run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101))
        with pytest.raises(TestWindowLocked):
            run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101, allow_test=True))
    monkeypatch.setattr("fare.guard.freeze_tag_exists", lambda: True)
    j, a, b, h = _missed(date(2026, 1, 20))
    doc = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101, allow_test=True))
    assert doc["window"] == "test"


def test_ui_response_has_no_future_and_outcome_only_last():
    j, a, b, h = _missed()
    for sc in SC.values():
        doc = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(sc, 505), S.synthetic_forecast())
        resp = to_replay_response(doc)
        assert resp["banner"] == "Historical replay: simulated feed, not live data"
        assert [f["outcome"] is not None for f in resp["frames"]] == [False] * (len(resp["frames"]) - 1) + [True]
        assert "summary" not in resp and "observed_events" not in resp
        for f in resp["frames"]:
            t = from_iso(f["t"])
            assert all(from_iso(o["reported_at"]) <= t for o in f["observed"])
        cut = frames_until(resp, resp["frames"][10]["t"])
        assert len(cut["frames"]) == 11


def test_no_future_check_catches_a_leak():
    j, a, b, h = _missed()
    resp = to_replay_response(run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101)))
    bad = copy.deepcopy(resp)
    late = resp["frames"][-1]["t"]
    bad["frames"][3]["observed"].append({"leg": 1, "station": "CNB", "event": "arrival", "event_time": late,
                                         "delay_min": 0, "reported_at": late, "received_at": None})
    with pytest.raises(AssertionError):
        assert_no_future(bad)
    bad2 = copy.deepcopy(resp)
    bad2["frames"][0]["outcome"] = resp["frames"][-1]["outcome"]
    with pytest.raises(AssertionError):
        assert_no_future(bad2)


def test_polling_policies_change_api_calls():
    j, a, b, h = _missed()
    a4 = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101, policy="a4"))
    fixed = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101, policy="fixed_120"))
    free = run_replay(j, a, b, h, ReferenceModel(), ReplayConfig(SC["base"], 101, policy="free_tier"))
    calls = {k: d["summary"]["api_calls"]["total"] for k, d in (("a4", a4), ("fixed", fixed), ("free", free))}
    assert calls["fixed"] < calls["a4"] and calls["free"] < calls["a4"]


def test_arrivals_between_is_point_in_time_and_excludes_replayed_runs():
    from fare.model_api import HistoryIndex, HistoryView
    j, a, b, h = _missed()
    idx = HistoryIndex(a + b + h)
    t = a[3].act_arr + timedelta(minutes=1)   # TDL arrival of the replayed leg-1 run has happened
    v = HistoryView(idx, t, exclude_runs=[a[0].run_key, b[0].run_key])
    got = v.arrivals_between(t - timedelta(hours=24))
    expect = [(r.act_arr - r.sched_arr).total_seconds() / 60 for r in h
              if r.act_arr and t - timedelta(hours=24) < r.act_arr < t]
    assert sorted(got) == sorted(expect)
    cnb = [(r.act_arr - r.sched_arr).total_seconds() / 60 for r in h
           if r.station_code == "CNB" and r.act_arr and t - timedelta(hours=24) < r.act_arr < t]
    assert sorted(v.arrivals_between(t - timedelta(hours=24), station="CNB")) == sorted(cnb)
    open_view = HistoryView(idx, t)
    assert len(open_view.arrivals_between(t - timedelta(hours=24))) > len(got)  # replayed run would leak in


def test_ui_stops_trimmed_to_journey_and_facts_hide_ranges():
    j, a, b, h = _missed()

    class Facts(SpyModel):
        def evaluate(self, ctx):
            return RiskOutput("H1", False, False, "facts", None, None,
                              (LegRange(1, 2, 3), LegRange(1, 2, 3)), "facts-v0")

    resp = to_replay_response(run_replay(j, a, b, h, Facts(), ReplayConfig(SC["base"], 101)),
                              station_names=S.STATION_NAMES)
    leg1 = [s["station"] for s in resp["stops"] if s["leg"] == 1]
    leg2 = [s["station"] for s in resp["stops"] if s["leg"] == 2]
    assert leg1[0] == "NDLS" and leg1[-1] == "CNB" and "LKO" not in leg1
    assert leg2[0] == "CNB" and leg2[-1] == "BSB"
    assert resp["stops"][0]["name"] == "New Delhi" and resp["journey"]["title"].startswith("New Delhi to")
    for f in resp["frames"]:
        if f["fare"]:
            assert all(l["delay_p50"] is None for l in f["fare"]["legs"])
