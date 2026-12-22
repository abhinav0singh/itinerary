"""Historical replay engine (V4 'Historical replay engine'; V4.1 A1, A3, A4, A5).

Replays one real two-leg journey tick by tick (15 min) through a simulated live
feed. At every tick tau the engine:

  1. plans polls with the shared A4 planner (fare.polling) and, for each polled
     train, stores the provider's latest reading with receipt_time = tau;
  2. builds an EvalContext holding only what was knowable at tau (A5 ages,
     A4 freshness, the forecast fetch of that moment, point-in-time history);
  3. calls the model through the RiskModel interface;
  4. derives the A3 evidence basis and runs the shared alert state machine.

The output is one JSON document (schema: fare/replay_schema.json, docs/replay_schema.md)
with separate lanes for observed outcomes, the simulated feed and model output.
Truth (the connection outcome and unreported stops) is joined only after the
last tick, and ``frame_at`` never returns anything revealed after its t.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Mapping, Sequence

from . import polling
from .alerts import AlertConfig, Observation, close as alert_close, initial_state, step as alert_step
from .evidence import EvidenceBasis, evidence_key, new_evidence
from .feedsim import FeedEvent, ProviderFeed, Scenario, simulate_run
from .forecast_source import ForecastSource, NullForecastSource

ALERTS_IMPL = "fare.alerts"
FORECAST_FRESH_MIN = 12 * 60  # A10: over 12 h the no-weather variant serves
from .model_api import (EvalContext, HistoryIndex, HistoryView, Journey, LiveReading, MCT_MIN, RiskModel, RiskOutput,
                        StopEvent)
from .timeutil import TICK, UTC, ceil_tick, floor_tick, from_iso, minutes, to_iso

SCHEMA_VERSION = "1.0.0"
ENGINE_VERSION = "replay-engine-0.1.0"
BANNER = "Historical replay: simulated feed, not live data"

DEV_START, DEV_END = date(2025, 2, 8), date(2026, 1, 15)
TEST_START, TEST_END = date(2026, 1, 16), date(2026, 2, 7)
HOLDOUT_START, HOLDOUT_END = date(2026, 12, 1), date(2026, 12, 16)

LIVE_HORIZON_MIN = 12 * 60
FORECAST_HORIZON_MIN = 48 * 60


class TestWindowLocked(RuntimeError):
    __test__ = False
    """Raised when a test-window journey is replayed before the eval-freeze exists (CLAUDE.md rule 2)."""


def window_of(d: date) -> str:
    if DEV_START <= d <= DEV_END:
        return "development"
    if TEST_START <= d <= TEST_END:
        return "test"
    if HOLDOUT_START <= d <= HOLDOUT_END:
        return "holdout_dec2026"
    return "outside_windows"


def assert_replay_allowed(journey: Journey, allow_test: bool = False) -> str:
    """Test-window and Dec 2026 holdout journeys are protected (CLAUDE.md rule 2): they need
    allow_test=True and the eval-freeze git tag (fare.guard.require_freeze)."""
    from .guard import FreezeRequired, protected, require_freeze
    w = window_of(journey.service_date)
    if protected(journey.service_date):
        if not allow_test:
            raise TestWindowLocked(f"{journey.pair_id} on {journey.service_date} is in a protected window ({w}); "
                                   "pass allow_test=True only for the single frozen run")
        try:
            require_freeze()
        except FreezeRequired as e:
            raise TestWindowLocked(str(e)) from e
    return w


@dataclass
class ReplayConfig:
    scenario: Scenario
    seed: int
    policy: polling.Policy = "a4"
    lead_hours: float = 24.0                 # slider starts this long before leg-1 departure
    provider_report_time_available: bool = True   # E2 outcome; False => age = time since received
    tick_budget: int | None = None
    hard_budget: int | None = None
    alert_cfg: AlertConfig = field(default_factory=AlertConfig)
    sub_id: str = "replay"
    allow_test: bool = False
    synthetic: bool = False
    include_frames: bool = True              # False for bulk alert evaluation (smaller output)


@dataclass
class _Held:
    ev: FeedEvent
    receipt_time: datetime


def _find_stop(stops: Sequence[StopEvent], station: str) -> StopEvent | None:
    for s in stops:
        if s.station_code == station:
            return s
    return None


def _hash_stops(stops: Sequence[StopEvent]) -> str:
    blob = json.dumps([[s.train_number, s.start_date.isoformat(), s.seq, s.station_code,
                        to_iso(s.sched_arr), to_iso(s.sched_dep), to_iso(s.act_arr), to_iso(s.act_dep)]
                       for s in stops], separators=(",", ":"))
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def replay_id_for(journey: Journey, model_version: str) -> str:
    """One replay id per journey and model; scenarios/seeds/policies are runs of it."""
    raw = f"{journey.pair_id}|{journey.service_date}|{model_version}"
    return "rp_" + hashlib.sha256(raw.encode()).hexdigest()[:12]


def run_id_for(journey: Journey, cfg: ReplayConfig, model_version: str) -> str:
    return f"{replay_id_for(journey, model_version)}.{cfg.scenario.name}.{cfg.policy}.s{cfg.seed}"


def connection_outcome(journey: Journey, leg1_stops: Sequence[StopEvent], leg2_stops: Sequence[StopEvent]) -> dict:
    """Truth, computed only after the replay ends. Exact: leg-2 recorded departure.
    Approximate: leg-2 departure delay taken as its arrival delay there (V4/A2)."""
    s1 = _find_stop(leg1_stops, journey.change_station)
    s2 = _find_stop(leg2_stops, journey.change_station)
    a1 = s1.act_arr if s1 else None
    t2 = None
    basis = None
    if s2 is not None:
        if journey.label_quality == "exact" and s2.act_dep is not None:
            t2, basis = s2.act_dep, "recorded_departure"
        elif s2.act_arr is not None and s2.sched_arr is not None:
            delay = max(0.0, minutes(s2.act_arr - s2.sched_arr))
            t2, basis = journey.sched_dep_change + timedelta(minutes=delay), "arrival_delay_as_departure_delay"
    if a1 is None or t2 is None:
        return {"missed": None, "label_quality": journey.label_quality, "reason": "missing actual times"}
    margin = minutes(t2 - a1) - MCT_MIN
    return {"missed": margin < 0, "label_quality": journey.label_quality, "mct_min": MCT_MIN,
            "leg1_actual_arr_change": to_iso(a1), "leg2_departure_change": to_iso(t2),
            "leg2_departure_basis": basis, "margin_after_mct_min": round(margin, 1)}


def _leg_delta(journey: Journey, leg: int, tau: datetime, predicted_delay: float) -> float:
    base = journey.sched_arr_change if leg == 0 else journey.sched_dep_change
    d = minutes(base + timedelta(minutes=max(0.0, predicted_delay)) - tau)
    # A4: a train whose connection time has passed is removed from polling
    return d if journey.connection_time > tau else 0.0


def _live_reading(h: _Held | None, tau: datetime, delta: float, prt_available: bool) -> LiveReading | None:
    if h is None:
        return None
    if prt_available:
        age, basis = minutes(tau - h.ev.provider_report_time), "since_report"
    else:
        age, basis = minutes(tau - h.receipt_time), "since_received"
    fresh = delta <= LIVE_HORIZON_MIN and polling.is_fresh(age, delta)
    return LiveReading(h.ev.train_number, h.ev.station_code, h.ev.seq, h.ev.kind, h.ev.delay_min,
                       h.ev.provider_report_time if prt_available else None, h.receipt_time,
                       round(age, 1), basis, fresh)


def _frame(i, tau, journey, polled, deltas, live, fc, out, evidence, state, acts, delta_min=None) -> dict:
    dconn = minutes(journey.connection_time - tau)
    return {
        "i": i, "t": to_iso(tau),
        "phase": "after_connection" if dconn <= 0 else "before_connection",
        "delta_to_connection_min": round(dconn, 1),
        "feed": [{
            "leg": k + 1,
            "polled": k in polled, "poll_reason": polled.get(k),
            "delta_min": round(deltas[k], 1),
            "reading": live[k].to_json() if live[k] else None,
        } for k in (0, 1)],
        "forecast": None if fc is None else {
            "fetch_time": to_iso(fc.fetch_time), "issue_time": to_iso(fc.issue_time),
            "content_hash": fc.content_hash, "age_min": round(fc.age_min(tau), 1),
            "age_basis": fc.age_basis},
        "model": None if out is None else dict(out.to_json(), delta_min=round(delta_min, 1)),
        "evidence": evidence,
        "alert": {"state": state, "actions": acts},
    }


def run_replay(journey: Journey, leg1_stops: Sequence[StopEvent], leg2_stops: Sequence[StopEvent],
               history, model: RiskModel, cfg: ReplayConfig,
               forecast: ForecastSource | None = None, observer=None) -> dict:
    """observer: optional fare.diagnostics.ReplayObserver. It receives one TickDiagnostic per
    pre-connection tick after the alert step and cannot change anything; with None (default)
    no diagnostic is built."""
    window = assert_replay_allowed(journey, cfg.allow_test)
    if not isinstance(history, HistoryIndex):
        history = HistoryIndex(history)
    forecast = forecast or NullForecastSource()
    legs_stops = (list(leg1_stops), list(leg2_stops))
    runs = [(journey.leg1.train_number, journey.leg1.start_date), (journey.leg2.train_number, journey.leg2.start_date)]
    for stops, run in zip(legs_stops, runs):
        if any(s.run_key != run for s in stops):
            raise ValueError(f"stops for {run} contain other runs")

    feeds = [ProviderFeed(simulate_run(st, cfg.scenario, cfg.seed)) for st in legs_stops]
    board = _find_stop(legs_stops[0], journey.leg1.board_station)
    alight = _find_stop(legs_stops[1], journey.leg2.alight_station)
    if board is None or board.sched_dep is None:
        raise ValueError("leg 1 boarding stop has no scheduled departure")
    start = floor_tick(board.sched_dep - timedelta(hours=cfg.lead_hours))
    end_candidates = [journey.connection_time]
    if alight is not None:
        end_candidates += [x for x in (alight.act_arr, alight.sched_arr) if x is not None]
    end = ceil_tick(max(end_candidates))

    held: list[_Held | None] = [None, None]
    received: dict[tuple[int, int, str], datetime] = {}
    last_poll: list[datetime | None] = [None, None]
    calls = [0, 0]
    predicted = [0.0, 0.0]
    last_p: float | None = None
    last_band: str | None = None
    band_only = False
    astate = initial_state(confirmed=True, sub_id=cfg.sub_id)
    prev_basis: EvidenceBasis | None = None
    frames: list[dict] = []
    transitions: list[dict] = []
    state_changes = 0
    closed = False

    tau = start
    i = 0
    while tau <= end:
        deltas = [_leg_delta(journey, k, tau, predicted[k]) for k in (0, 1)]

        # 1. A4 poll plan (identical planner to production)
        trains = []
        for k in (0, 1):
            lr = _live_reading(held[k], tau, deltas[k], cfg.provider_report_time_available)
            trains.append(polling.TrainPollState(k, deltas[k], last_p, last_band, band_only, last_poll[k],
                                                 lr.age_min if lr else None))
        plan = polling.plan_tick(tau, trains, cfg.policy, cfg.tick_budget, cfg.hard_budget)
        polled = {d.key: d.reason for d in plan.polls}
        for k in polled:
            calls[k] += 1
            last_poll[k] = tau
            ev = feeds[k].latest(tau)
            if ev is not None and (held[k] is None or ev.order != held[k].ev.order):
                held[k] = _Held(ev, tau)
                received.setdefault((k, ev.seq, ev.kind), tau)

        # 2. point-in-time context
        live = tuple(_live_reading(held[k], tau, deltas[k], cfg.provider_report_time_available) for k in (0, 1))
        fc = forecast.snapshot(tau)
        if fc is not None and fc.fetch_time > tau:
            raise AssertionError("forecast fetched after prediction time")
        ctx = EvalContext(tau, journey, live, fc, HistoryView(history, tau, exclude_runs=runs))

        after_connection = tau >= journey.connection_time
        if after_connection:
            # connection resolved: the model lane stops; observed and feed lanes continue to arrival
            if not closed:
                astate, actions = alert_close(astate, tau, "journey_ended")
                closed = True
                transitions.append({"t": to_iso(tau), "type": "close", "transition": actions[0].transition if actions else None,
                                    "alert_id": None, "evidence_key": None, "p": None, "band": None, "kind": None,
                                    "minutes_before_connection": 0.0})
                acts = [a.to_dict() for a in actions]
            else:
                acts = []
            if cfg.include_frames:
                frames.append(_frame(i, tau, journey, polled, deltas, live, fc, None, None, astate.state, acts))
            tau += TICK
            i += 1
            continue

        # 3. model
        out: RiskOutput = model.evaluate(ctx)
        last_p = out.p_internal if out.p_internal is not None else out.p
        last_band = out.band
        band_only = out.evidence_level == "band"
        for k in (0, 1):
            # Δ uses scheduled + predicted delay; a held (even stale) live delay is a floor,
            # so a train that went quiet is not dropped from polling early.
            p50 = out.legs[k].delay_p50 if out.legs[k].delay_p50 is not None else 0.0
            predicted[k] = max(p50, held[k].ev.delay_min if held[k] else 0.0)

        # 4. A3 evidence + alert state machine
        basis = EvidenceBasis(
            live_report_times=tuple(
                (to_iso(h.ev.provider_report_time) if cfg.provider_report_time_available else to_iso(h.receipt_time))
                if h else None for h in held),
            forecast_content_hash=fc.content_hash if fc else None,
            forecast_issue_time=to_iso(fc.issue_time) if fc else None)
        ek = evidence_key(basis, out.model_version)
        live_changed, fc_changed = new_evidence(prev_basis, basis)
        prev_basis = basis
        dconn = minutes(journey.connection_time - tau)
        if dconn < LIVE_HORIZON_MIN and out.used_live:
            kind = "live"
        elif dconn < FORECAST_HORIZON_MIN:
            kind = "forecast"
        else:
            kind = "none"
        if kind == "live":
            # newest live reading (by report time) must be fresh under A4
            k_new = max((k for k in (0, 1) if live[k] is not None),
                        key=lambda k: basis.live_report_times[k], default=None)
            obs_fresh = bool(k_new is not None and live[k_new].fresh)
        elif kind == "forecast":
            obs_fresh = fc is not None and fc.age_min(tau) <= FORECAST_FRESH_MIN
        else:
            obs_fresh = False

        actions = []
        if not closed:
            obs = Observation(t=tau, p=out.p, band=out.band, evidence_level=out.evidence_level, kind=kind,
                              basis=basis, fresh=obs_fresh, model_version=out.model_version)
            state_before = astate
            astate, actions = alert_step(astate, obs, cfg.alert_cfg)
            if observer is not None:
                from .diagnostics import build_tick
                observer.on_tick(build_tick(
                    journey=journey, run_id=run_id_for(journey, cfg, model.version), cfg=cfg, i=i, tau=tau,
                    trains=tuple(trains), plan=plan, held=tuple(held), live=live, out=out, obs=obs, kind=kind,
                    obs_fresh=obs_fresh, basis=basis, ek=ek, live_changed=live_changed, fc_changed=fc_changed,
                    state_before=state_before, state_after=astate, actions=tuple(actions), dconn=dconn))
        acts = [a.to_dict() for a in actions]
        for a in acts:
            if a.get("type") in ("alert", "all_clear", "suppressed_cap", "transition"):
                state_changes += 1
                transitions.append({"t": to_iso(tau), "type": a["type"], "transition": a.get("transition"),
                                    "alert_id": a.get("alert_id"), "evidence_key": a.get("evidence_key"),
                                    "p": out.p, "band": out.band, "kind": kind,
                                    "minutes_before_connection": round(dconn, 1)})

        if cfg.include_frames:
            frames.append(_frame(i, tau, journey, polled, deltas, live, fc, out,
                                 {"key": ek, "kind": kind, "live_changed": live_changed,
                                  "forecast_changed": fc_changed, "fresh": obs_fresh},
                                 astate.state, acts, ctx.delta_min))
        tau += TICK
        i += 1

    # ---- post-replay join (truth) ----
    observed = []
    for k, f in enumerate(feeds):
        for e in f.events:
            observed.append({
                "leg": k + 1, "train": e.train_number, "station_code": e.station_code, "seq": e.seq,
                "kind": e.kind, "sched_time": to_iso(e.sched_time), "event_time": to_iso(e.event_time),
                "delay_min": round(e.delay_min, 1), "reported": e.reported,
                "latency_min": None if e.latency_min is None else round(e.latency_min, 1),
                "provider_report_time": to_iso(e.provider_report_time),
                "received_at": to_iso(received.get((k, e.seq, e.kind))),
                # observed lane reveals a stop when its simulated report arrives; unreported ones at the end
                "revealed_at": to_iso(e.provider_report_time if e.reported else end),
            })
    observed.sort(key=lambda o: (o["revealed_at"], o["leg"], o["seq"], o["kind"]))

    alerts = [x for x in transitions if x["type"] == "alert"]
    clears = [x for x in transitions if x["type"] == "all_clear"]
    doc = {
        "schema_version": SCHEMA_VERSION,
        "replay_id": replay_id_for(journey, model.version),
        "run_id": run_id_for(journey, cfg, model.version),
        "banner": BANNER,
        "synthetic": cfg.synthetic,
        "engine_version": ENGINE_VERSION,
        "alerts_impl": ALERTS_IMPL,
        "model_version": model.version,
        "window": window,
        "journey": journey.to_json(),
        "scenario": cfg.scenario.to_json(),
        "seed": cfg.seed,
        "polling": {"policy": cfg.policy, "tick_min": int(TICK.total_seconds() // 60),
                    "tick_budget": cfg.tick_budget, "hard_budget": cfg.hard_budget},
        "age_definition": ("since_report" if cfg.provider_report_time_available
                           else "since_received"),
        "timeline": {"start": to_iso(start), "end": to_iso(end), "n_frames": i,
                     "connection_time": to_iso(journey.connection_time)},
        "input_hashes": {"leg1_stops": _hash_stops(legs_stops[0]), "leg2_stops": _hash_stops(legs_stops[1])},
        "stops": [{"leg": k + 1, "station": st.station_code, "seq": st.seq,
                   "sched_arr": to_iso(st.sched_arr), "sched_dep": to_iso(st.sched_dep)}
                  for k, sts in enumerate(legs_stops) for st in sts],
        "observed_events": observed,
        "frames": frames,
        "summary": {
            "api_calls": {"leg1": calls[0], "leg2": calls[1], "total": sum(calls)},
            "alert_state_changes": state_changes,
            "alerts_sent": len(alerts), "all_clears_sent": len(clears),
            "first_alert_t": alerts[0]["t"] if alerts else None,
            "transitions": transitions,
            "final_state": astate.state,
        },
        "outcome": connection_outcome(journey, legs_stops[0], legs_stops[1]),
    }
    return doc


