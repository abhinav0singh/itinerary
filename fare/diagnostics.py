"""Typed replay diagnostics for FM-ARI (diagnostic only; never shown to passengers).

Responsibility: describe, per replay tick, what the poller, feed, model, evidence rule and
alert state machine did, and which conditions would block an alert, WITHOUT changing any of
them. The replay calls ``observer.on_tick(TickDiagnostic)`` after the state machine step;
with ``observer=None`` (the default) no diagnostic is built at all.

Invariants
  * no outcome field: the connection outcome is joined only after the replay finishes;
  * internal scores (p_internal) live only here, never in API responses or replay views;
  * every value is copied from the replay's own locals or recomputed by pure functions;
    nothing here is fed back into polling, the model or the state machine;
  * time names follow V4.1 A5: event_time, provider_report_time, receipt_time,
    prediction_time (``t``). In the simulator a report becomes available at the provider at
    its provider_report_time, so ``availability_time`` equals it and is labelled as such.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Optional, Protocol, Sequence

from .alerts import (ALERTED, CLEARED, ELEVATED, WATCHING, AlertConfig, AlertState, Observation,
                     _add_distinct, _entry, _is_clearing, _is_elevating, _is_escalating, _streak_satisfied, _escalation_satisfied,
                     _uses_band, _uses_p)
from .evidence import new_evidence
from .timeutil import to_iso

SCHEMA = "fm-ari-tick-diag/1"

# blocker codes (independently evaluated; several can hold at once)
NOT_NEW = "not_new"
NO_SIGNAL = "no_signal"            # facts level, kind none, or no p/band
STALE = "stale"
BELOW_ELEVATE = "below_elevate"    # watching/cleared and the reading would not elevate
BELOW_ESCALATE = "below_escalate"  # elevated and the reading would not escalate
STREAK_SHORT = "streak_short"      # adding this reading leaves < 2 distinct entries
SPAN_SHORT = "span_short"          # 2+ live entries but report-time span < live_min_gap_min
RATE_LIMITED = "rate_limited"
CAP = "cap"
FORECAST_NO_FC = "forecast_kind_without_forecast"


def journey_key(journey) -> str:
    """Model-independent identity of a journey (replay_id includes the model version)."""
    raw = "|".join([journey.pair_id, journey.service_date.isoformat(),
                    journey.leg1.train_number, journey.leg1.start_date.isoformat(),
                    journey.leg2.train_number, journey.leg2.start_date.isoformat()])
    return "jk_" + hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class LegDiag:
    leg: int
    # polling
    leg_delta_min: float
    eligible: bool                 # the planner had an interval for this leg (or fixed_120 window)
    selected: bool
    poll_reason: Optional[str]
    interval_min: Optional[float]
    priority: Optional[float]
    skipped_budget: bool
    # feed (the reading held after this tick's poll)
    station: Optional[str]
    seq: Optional[int]
    event: Optional[str]
    delay_min: Optional[float]
    event_time: Optional[str]
    provider_report_time: Optional[str]
    availability_time: Optional[str]   # simulator: equal to provider_report_time
    receipt_time: Optional[str]
    # freshness
    age_min: Optional[float]
    age_basis: Optional[str]
    deadline_min: Optional[float]
    deadline_basis: str                # 'leg_delta' in replay today
    fresh: bool


@dataclass(frozen=True)
class TickDiagnostic:
    schema: str
    journey_key: str
    run_id: str
    scenario: str
    seed: int
    policy: str
    tick_index: int
    t: str
    delta_to_connection_min: float
    legs: tuple
    # prediction
    horizon: str
    evidence_level: str
    band: Optional[str]
    p_public: Optional[float]
    p_internal: Optional[float]
    used_live: bool
    inputs_used: tuple
    facts_reason: Optional[str]
    model_warnings: tuple
    # evidence
    evidence_key: str
    live_changed: bool
    forecast_changed: bool
    obs_kind: str
    obs_fresh: bool
    is_new: bool
    streak_identity: Optional[str]
    # state machine
    state_before: str
    state_after: str
    esc_before: tuple
    esc_after: tuple
    clr_before: tuple
    clr_after: tuple
    actions: tuple
    actual_rejection: Optional[str]    # what step() actually returned when nothing was sent
    blockers: tuple                    # independently evaluated, overlapping
    alert_id: Optional[str]
    minutes_before_connection: float

    def to_json(self) -> dict:
        d = asdict(self)
        d["legs"] = [asdict(x) if not isinstance(x, dict) else x for x in self.legs]
        return d


class ReplayObserver(Protocol):
    def on_tick(self, diag: TickDiagnostic) -> None: ...


@dataclass
class ListObserver:
    ticks: list = field(default_factory=list)

    def on_tick(self, diag: TickDiagnostic) -> None:
        self.ticks.append(diag)


# ------------------------------------------------------------------ pure helpers


def facts_reason(out, live: Sequence) -> Optional[str]:
    """Why the output carries no usable signal, from the model's own output only."""
    if out.evidence_level != "facts":
        return None
    if "insufficient_history" in out.warnings:
        return "insufficient_history"
    if out.horizon != "H0":
        return "outside_H0"
    if not out.used_live:
        if any(r is not None and r.fresh for r in live):
            return "fresh_live_not_usable"   # e.g. no schedule offset / outside hrs_to_change
        return "no_fresh_live"
    return "level_cap"


def _streak_view(streak) -> tuple:
    return tuple(e.report_time or e.fc_hash for e in streak)


def independent_blockers(state: AlertState, obs: Observation, cfg: AlertConfig) -> tuple:
    """Every condition that would stop this observation from producing an alert, each
    evaluated on its own (the state machine stops at the first one it meets)."""
    b = []
    live_new, fc_new = new_evidence(state.last_basis, obs.basis)
    is_new = (live_new or fc_new) if obs.kind != "forecast" else fc_new
    if not is_new:
        b.append(NOT_NEW)
    usable = obs.kind in ("live", "forecast") and obs.evidence_level != "facts" and (_uses_p(obs) or _uses_band(obs))
    if not usable:
        b.append(NO_SIGNAL)
    if obs.kind == "forecast" and obs.basis.forecast_content_hash is None:
        b.append(FORECAST_NO_FC)
    if not obs.fresh:
        b.append(STALE)
    if usable:
        if state.state in (WATCHING, CLEARED) and not _is_elevating(obs, cfg):
            b.append(BELOW_ELEVATE)
        strong = _uses_p(obs) and obs.kind == "live" and live_new and obs.p >= cfg.alert_single_p
        if not _is_escalating(obs, cfg) and not strong:
            b.append(BELOW_ESCALATE)
        elif not strong:
            base = state.esc if state.state == ELEVATED else ()
            esc = _add_distinct(base, _entry(obs))
            if _escalation_satisfied(esc, cfg):
                pass
            elif not _streak_satisfied(esc, cfg, need_gap=False):
                b.append(STREAK_SHORT)
            else:
                b.append(SPAN_SHORT)
    if state.alerts_sent >= cfg.max_alerts:
        b.append(CAP)
    elif state.last_alert_at is not None:
        from .timesem import parse
        if (obs.t - parse(state.last_alert_at)).total_seconds() / 60.0 < cfg.min_alert_spacing_min:
            b.append(RATE_LIMITED)
    return tuple(b)


def actual_rejection(actions) -> Optional[str]:
    """The state machine's own answer when it sent nothing (type, or type:reason)."""
    if any(a.type == "alert" for a in actions):
        return None
    if not actions:
        return "none"
    a = actions[-1]
    return a.type if not a.reason else f"{a.type}:{a.reason}"


def iso(x: Optional[datetime]) -> Optional[str]:
    return to_iso(x) if x is not None else None


def _interval(policy: str, tr) -> tuple[bool, Optional[float]]:
    from . import polling
    if policy == "fixed_120":
        ok = 0 < tr.delta_min <= polling.DELTA_MAX_CLAMP
        return ok, (120.0 if ok else None)
    if policy == "free_tier" and tr.delta_min > 180.0:
        return False, None
    iv = (polling.base_interval(tr.delta_min) if policy == "free_tier"
          else polling.effective_interval(tr.delta_min, tr.p, tr.band))
    return iv is not None, iv


def build_tick(*, journey, run_id: str, cfg, i: int, tau, trains, plan, held, live, out, obs, kind: str,
               obs_fresh: bool, basis, ek: str, live_changed: bool, fc_changed: bool,
               state_before: AlertState, state_after: AlertState, actions, dconn: float) -> TickDiagnostic:
    """Assemble one TickDiagnostic from copies of the replay's locals (no side effects)."""
    from . import polling
    from .evidence import latest_live_report_time
    polled = {d.key: d for d in plan.polls}
    legs = []
    for k in (0, 1):
        tr = trains[k]
        eligible, iv = _interval(cfg.policy, tr)
        d = polled.get(k)
        h = held[k]
        lr = live[k]
        ev = h.ev if h is not None else None
        legs.append(LegDiag(
            leg=k + 1, leg_delta_min=round(tr.delta_min, 1), eligible=eligible, selected=d is not None,
            poll_reason=d.reason if d else None, interval_min=iv,
            priority=(round(d.priority, 3) if d else (round(polling.priority(tr.delta_min, tr.p, tr.band,
                      tr.reading_age_min, tr.band_only), 3) if eligible and cfg.policy != "fixed_120" else None)),
            skipped_budget=k in plan.skipped_budget,
            station=ev.station_code if ev else None, seq=ev.seq if ev else None, event=ev.kind if ev else None,
            delay_min=ev.delay_min if ev else None, event_time=iso(ev.event_time) if ev else None,
            provider_report_time=iso(ev.provider_report_time) if ev else None,
            availability_time=iso(ev.provider_report_time) if ev else None,
            receipt_time=iso(h.receipt_time) if h else None,
            age_min=lr.age_min if lr else None, age_basis=lr.age_basis if lr else None,
            deadline_min=polling.hard_deadline(tr.delta_min), deadline_basis="leg_delta",
            fresh=bool(lr and lr.fresh)))
    live_new, fc_new = new_evidence(state_before.last_basis, basis)
    is_new = (live_new or fc_new) if kind != "forecast" else fc_new
    alert_ids = [a.alert_id for a in actions if a.type == "alert"]
    return TickDiagnostic(
        schema=SCHEMA, journey_key=journey_key(journey), run_id=run_id, scenario=cfg.scenario.name,
        seed=cfg.seed, policy=cfg.policy, tick_index=i, t=iso(tau), delta_to_connection_min=round(dconn, 1),
        legs=tuple(legs), horizon=out.horizon, evidence_level=out.evidence_level, band=out.band,
        p_public=out.p, p_internal=out.p_internal, used_live=out.used_live,
        inputs_used=tuple(getattr(out, "inputs_used", ()) or ()), facts_reason=facts_reason(out, live),
        model_warnings=tuple(out.warnings), evidence_key=ek, live_changed=live_changed,
        forecast_changed=fc_changed, obs_kind=kind, obs_fresh=obs_fresh, is_new=is_new,
        streak_identity=latest_live_report_time(basis),
        state_before=state_before.state, state_after=state_after.state,
        esc_before=_streak_view(state_before.esc), esc_after=_streak_view(state_after.esc),
        clr_before=_streak_view(state_before.clr), clr_after=_streak_view(state_after.clr),
        actions=tuple(a.type if not a.reason else f"{a.type}:{a.reason}" for a in actions),
        actual_rejection=actual_rejection(actions),
        blockers=independent_blockers(state_before, obs, cfg.alert_cfg) if obs is not None else (),
        alert_id=alert_ids[0] if alert_ids else None, minutes_before_connection=round(dconn, 1))
