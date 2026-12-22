"""Alert state machine (V4 'six states, fresh-data guard' + V4.1 A3 evidence rule).

Pure functions only: the same code runs in replay and in production. No I/O, no clock.

States
    pending   subscription not confirmed: nothing is ever sent
    watching  confirmed, no alert
    elevated  risk rising (p >= 0.5, or a High band)
    alerted   alert email sent
    cleared   all-clear sent
    closed    journey ended, train cancelled, unsubscribed or expired (terminal, from any state)

Transitions (thresholds are AlertConfig defaults, tuned only on the calibration window)
    pending  -> watching   confirm()
    watching -> elevated   p >= 0.5                          (band: High)
    elevated -> watching   p < 0.4                           (band: Low)
    elevated -> alerted    p >= 0.6 on two distinct observations (A3), or
                           p >= 0.8 on one new, fresh live observation
    alerted  -> cleared    p < 0.3 on two distinct observations   (band: Low twice)
    cleared  -> elevated   p >= 0.5 again                    (band: High)
    alerted  -> alerted    re-alert only if p rose >= 0.15 since the last alert
    any      -> closed     close()

Guards
    * A3 new evidence: an observation whose basis carries no new live reading and no new
      forecast issue moves nothing (action ``no_new_evidence``). A model-version change
      alone is not new evidence.
    * Distinct observations, by kind:
        live      - different live report times, and for escalation the two must be at
                    least 15 min apart by provider report time
        forecast  - different forecast content hashes (12-48 h out, no live state)
    * Fresh-data guard: an observation that is not fresh moves nothing (``stale_hold``).
      Single-reading alerts additionally need the live reading itself to be new.
    * Evidence ladder: 'facts' never moves the machine. 'band' uses High as an escalating
      reading, Low as a clearing reading, Medium holds (and leaves streaks untouched).
    * At most 3 alert emails per subscription, at least 60 min apart. An escalation inside
      the 60 min window stays in its state (``rate_limited``) and may alert later; once the
      cap is reached the machine still moves to alerted but sends nothing
      (``suppressed_cap``). All-clear emails are not counted against the cap.
    * kind 'none' (beyond 48 h) never moves the machine.

Every email action carries alert_id = hash(sub_id, transition, evidence_key) (A6), which
the service records with a conditional write before publishing.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from fare.evidence import EvidenceBasis, evidence_key, latest_live_report_time, new_evidence
from fare.timesem import parse

__all__ = [
    "PENDING",
    "WATCHING",
    "ELEVATED",
    "ALERTED",
    "CLEARED",
    "CLOSED",
    "STATES",
    "AlertConfig",
    "Observation",
    "Action",
    "AlertState",
    "initial_state",
    "confirm",
    "close",
    "step",
    "alert_id_for",
]

PENDING = "pending"
WATCHING = "watching"
ELEVATED = "elevated"
ALERTED = "alerted"
CLEARED = "cleared"
CLOSED = "closed"
STATES = (PENDING, WATCHING, ELEVATED, ALERTED, CLEARED, CLOSED)

# Action types
A_ALERT = "alert"
A_ALL_CLEAR = "all_clear"
A_CLOSE = "close"
A_TRANSITION = "transition"  # state change that sends nothing (e.g. watching->elevated)
A_NO_NEW_EVIDENCE = "no_new_evidence"
A_STALE_HOLD = "stale_hold"
A_NO_SIGNAL = "no_signal"  # facts-only, kind 'none', or no p/band
A_NOT_CONFIRMED = "not_confirmed"
A_RATE_LIMITED = "rate_limited"
A_SUPPRESSED_CAP = "suppressed_cap"
A_HOLD = "hold"  # new evidence, nothing to do


@dataclass(frozen=True)
class AlertConfig:
    elevate_p: float = 0.5
    deelevate_p: float = 0.4
    alert_p: float = 0.6
    alert_single_p: float = 0.8
    clear_p: float = 0.3
    live_min_gap_min: float = 15.0
    realert_delta: float = 0.15
    max_alerts: int = 3
    min_alert_spacing_min: float = 60.0
    # Escalation (elevated -> alerted) on live evidence: how many distinct qualifying live
    # reports are needed. 2 (default) = two reports >= live_min_gap_min apart (original A3
    # rule). 1 = one fresh, new, qualifying live report is enough, with no span test.
    # Clearing is NOT affected by this setting (FM-ARI-02 D4).
    escalate_min_live_reports: int = 2


@dataclass(frozen=True)
class Observation:
    """One evaluation of a journey's risk.

    t: prediction time (aware datetime).
    p: miss probability when evidence_level == 'probability', else may be None.
    band: 'low' | 'medium' | 'high' | None.
    evidence_level: 'probability' | 'band' | 'facts'.
    kind: 'live' (within 12 h and the model used live state), 'forecast' (within 48 h
        otherwise) or 'none' (beyond 48 h).
    basis: EvidenceBasis of this evaluation.
    fresh: the newest input of this kind is fresh (live: within the A4 hard deadline;
        forecast: within 12 h).
    model_version: for the evidence key only.
    """

    t: datetime
    p: Optional[float]
    band: Optional[str]
    evidence_level: str
    kind: str
    basis: EvidenceBasis
    fresh: bool
    model_version: str = "unknown"

    @property
    def key(self) -> str:
        return evidence_key(self.basis, self.model_version)


@dataclass(frozen=True)
class Action:
    type: str
    transition: Optional[str] = None
    alert_id: Optional[str] = None
    p: Optional[float] = None
    band: Optional[str] = None
    evidence_key: Optional[str] = None
    reason: Optional[str] = None

    @property
    def sends_email(self) -> bool:
        return self.type in (A_ALERT, A_ALL_CLEAR)

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass(frozen=True)
class _StreakEntry:
    kind: str
    report_time: Optional[str]  # latest live report time (live kind)
    fc_hash: Optional[str]  # forecast content hash (forecast kind)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "report_time": self.report_time, "fc_hash": self.fc_hash}

    @classmethod
    def from_dict(cls, d: dict) -> "_StreakEntry":
        return cls(d.get("kind", "live"), d.get("report_time"), d.get("fc_hash"))


@dataclass(frozen=True)
class AlertState:
    sub_id: str
    state: str = PENDING
    version: int = 0
    alerts_sent: int = 0
    all_clears_sent: int = 0
    last_alert_at: Optional[str] = None
    last_alert_p: Optional[float] = None
    last_basis: Optional[EvidenceBasis] = None
    last_key: Optional[str] = None
    last_p: Optional[float] = None
    last_band: Optional[str] = None
    esc: Tuple[_StreakEntry, ...] = ()
    clr: Tuple[_StreakEntry, ...] = ()
    closed_reason: Optional[str] = None

    # ---- serialisation (JSON / DynamoDB friendly; floats as float) ----
    def to_dict(self) -> dict:
        return {
            "sub_id": self.sub_id,
            "state": self.state,
            "version": self.version,
            "alerts_sent": self.alerts_sent,
            "all_clears_sent": self.all_clears_sent,
            "last_alert_at": self.last_alert_at,
            "last_alert_p": self.last_alert_p,
            "last_basis": self.last_basis.to_dict() if self.last_basis else None,
            "last_key": self.last_key,
            "last_p": self.last_p,
            "last_band": self.last_band,
            "esc": [e.to_dict() for e in self.esc],
            "clr": [e.to_dict() for e in self.clr],
            "closed_reason": self.closed_reason,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AlertState":
        def _f(v):
            return None if v is None else float(v)

        return cls(
            sub_id=d["sub_id"],
            state=d.get("state", PENDING),
            version=int(d.get("version", 0)),
            alerts_sent=int(d.get("alerts_sent", 0)),
            all_clears_sent=int(d.get("all_clears_sent", 0)),
            last_alert_at=d.get("last_alert_at"),
            last_alert_p=_f(d.get("last_alert_p")),
            last_basis=EvidenceBasis.from_dict(d["last_basis"]) if d.get("last_basis") else None,
            last_key=d.get("last_key"),
            last_p=_f(d.get("last_p")),
            last_band=d.get("last_band"),
            esc=tuple(_StreakEntry.from_dict(e) for e in d.get("esc") or ()),
            clr=tuple(_StreakEntry.from_dict(e) for e in d.get("clr") or ()),
            closed_reason=d.get("closed_reason"),
        )


def alert_id_for(sub_id: str, transition: str, ev_key: str) -> str:
    raw = f"{sub_id}|{transition}|{ev_key}".encode("utf-8")
    return "al_" + hashlib.sha256(raw).hexdigest()[:20]


def initial_state(confirmed: bool = False, sub_id: str = "replay") -> AlertState:
    return AlertState(sub_id=sub_id, state=WATCHING if confirmed else PENDING)


def confirm(state: AlertState) -> Tuple[AlertState, List[Action]]:
    if state.state != PENDING:
        return state, []
    t = f"{PENDING}->{WATCHING}"
    return replace(state, state=WATCHING, version=state.version + 1), [
        Action(A_TRANSITION, transition=t, reason="confirmed")
    ]


def close(
    state: AlertState, t: Optional[datetime] = None, reason: str = "journey_ended"
) -> Tuple[AlertState, List[Action]]:
    """Terminal from any state. reason: journey_ended | cancelled | unsubscribed | expired."""
    if state.state == CLOSED:
        return state, []
    tr = f"{state.state}->{CLOSED}"
    return (
        replace(state, state=CLOSED, closed_reason=reason, version=state.version + 1, esc=(), clr=()),
        [Action(A_CLOSE, transition=tr, reason=reason)],
    )


# --------------------------------------------------------------------------------------
# reading classification


def _uses_p(obs: Observation) -> bool:
    return obs.evidence_level == "probability" and obs.p is not None


def _uses_band(obs: Observation) -> bool:
    return obs.evidence_level == "band" and obs.band in ("low", "medium", "high")


def _is_elevating(obs: Observation, cfg: AlertConfig) -> bool:
    return (_uses_p(obs) and obs.p >= cfg.elevate_p) or (_uses_band(obs) and obs.band == "high")


def _is_escalating(obs: Observation, cfg: AlertConfig) -> bool:
    return (_uses_p(obs) and obs.p >= cfg.alert_p) or (_uses_band(obs) and obs.band == "high")


def _is_deelevating(obs: Observation, cfg: AlertConfig) -> bool:
    return (_uses_p(obs) and obs.p < cfg.deelevate_p) or (_uses_band(obs) and obs.band == "low")


def _is_clearing(obs: Observation, cfg: AlertConfig) -> bool:
    return (_uses_p(obs) and obs.p < cfg.clear_p) or (_uses_band(obs) and obs.band == "low")


def _is_neutral_band(obs: Observation) -> bool:
    return _uses_band(obs) and obs.band == "medium"


# --------------------------------------------------------------------------------------
# streaks of distinct observations


def _entry(obs: Observation) -> _StreakEntry:
    return _StreakEntry(
        kind=obs.kind,
        report_time=latest_live_report_time(obs.basis),
        fc_hash=obs.basis.forecast_content_hash,
    )


def _add_distinct(streak: Tuple[_StreakEntry, ...], e: _StreakEntry) -> Tuple[_StreakEntry, ...]:
    for x in streak:
        if x.kind != e.kind:
            continue
        if e.kind == "live" and x.report_time == e.report_time:
            return streak
        if e.kind == "forecast" and x.fc_hash == e.fc_hash:
            return streak
    return streak + (e,)


def _streak_satisfied(
    streak: Tuple[_StreakEntry, ...], cfg: AlertConfig, need_gap: bool
) -> bool:
    live = [parse(x.report_time) for x in streak if x.kind == "live" and x.report_time]
    fc = {x.fc_hash for x in streak if x.kind == "forecast" and x.fc_hash}
    if len(fc) >= 2:
        return True
    if len(live) >= 2:
        if not need_gap:
            return True
        span = (max(live) - min(live)).total_seconds() / 60.0
        return span >= cfg.live_min_gap_min
    return False


def _escalation_satisfied(streak: Tuple[_StreakEntry, ...], cfg: AlertConfig) -> bool:
    """Escalation only. Clearing keeps calling _streak_satisfied(need_gap=False)."""
    if cfg.escalate_min_live_reports <= 1 and any(x.kind == "live" and x.report_time for x in streak):
        return True
    return _streak_satisfied(streak, cfg, need_gap=True)


# --------------------------------------------------------------------------------------
# alert sending policy


def _try_alert(
    s: AlertState, obs: Observation, cfg: AlertConfig, from_state: str
) -> Tuple[AlertState, List[Action]]:
    tr = f"{from_state}->{ALERTED}"
    key = obs.key
    if s.alerts_sent >= cfg.max_alerts:
        ns = replace(s, state=ALERTED, esc=(), clr=())
        return ns, [Action(A_SUPPRESSED_CAP, transition=tr, p=obs.p, band=obs.band, evidence_key=key, reason="three_alert_cap")]
    if s.last_alert_at is not None:
        gap = (obs.t - parse(s.last_alert_at)).total_seconds() / 60.0
        if gap < cfg.min_alert_spacing_min:
            return s, [Action(A_RATE_LIMITED, transition=tr, p=obs.p, band=obs.band, evidence_key=key, reason=f"last_alert_{gap:.0f}_min_ago")]
    ns = replace(
        s,
        state=ALERTED,
        alerts_sent=s.alerts_sent + 1,
        last_alert_at=obs.t.isoformat(),
        last_alert_p=obs.p if _uses_p(obs) else None,
        esc=(),
        clr=(),
    )
    return ns, [Action(A_ALERT, transition=tr, alert_id=alert_id_for(s.sub_id, tr, key), p=obs.p, band=obs.band, evidence_key=key)]


# --------------------------------------------------------------------------------------
# per-state handlers (all assume: new evidence, fresh, usable signal, not pending/closed)


def _on_elevated(s: AlertState, obs: Observation, cfg: AlertConfig, live_new: bool) -> Tuple[AlertState, List[Action]]:
    if _is_deelevating(obs, cfg):
        tr = f"{ELEVATED}->{WATCHING}"
        return replace(s, state=WATCHING, esc=(), clr=()), [Action(A_TRANSITION, transition=tr, p=obs.p, band=obs.band, evidence_key=obs.key)]
    # strong single live reading: must itself be new and fresh (fresh already checked)
    if _uses_p(obs) and obs.kind == "live" and live_new and obs.p >= cfg.alert_single_p:
        return _try_alert(s, obs, cfg, ELEVATED)
    if _is_escalating(obs, cfg):
        esc = _add_distinct(s.esc, _entry(obs))
        s2 = replace(s, esc=esc)
        if _escalation_satisfied(esc, cfg):
            return _try_alert(s2, obs, cfg, ELEVATED)
        return s2, [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=obs.key, reason=f"escalation_streak_{len(esc)}")]
    if _is_neutral_band(obs):
        return s, [Action(A_HOLD, band=obs.band, evidence_key=obs.key, reason="medium_band_holds")]
    # between deelevate and alert thresholds: hysteresis band; reset the escalation streak
    return replace(s, esc=()), [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=obs.key, reason="hysteresis")]


def _enter_elevated(s: AlertState, obs: Observation, cfg: AlertConfig, from_state: str, live_new: bool) -> Tuple[AlertState, List[Action]]:
    tr = f"{from_state}->{ELEVATED}"
    s1 = replace(s, state=ELEVATED, esc=(), clr=())
    acts = [Action(A_TRANSITION, transition=tr, p=obs.p, band=obs.band, evidence_key=obs.key)]
    # the same observation may already be escalating (counts once) or strong
    s2, more = _on_elevated(s1, obs, cfg, live_new)
    more = [a for a in more if a.type != A_HOLD or a.reason.startswith("escalation_streak")]
    return s2, acts + more


def _on_alerted(s: AlertState, obs: Observation, cfg: AlertConfig, live_new: bool) -> Tuple[AlertState, List[Action]]:
    if _is_clearing(obs, cfg):
        clr = _add_distinct(s.clr, _entry(obs))
        if _streak_satisfied(clr, cfg, need_gap=False):
            tr = f"{ALERTED}->{CLEARED}"
            ns = replace(s, state=CLEARED, clr=(), esc=(), all_clears_sent=s.all_clears_sent + 1)
            return ns, [Action(A_ALL_CLEAR, transition=tr, alert_id=alert_id_for(s.sub_id, tr, obs.key), p=obs.p, band=obs.band, evidence_key=obs.key)]
        return replace(s, clr=clr), [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=obs.key, reason=f"clear_streak_{len(clr)}")]
    if _is_neutral_band(obs):
        return s, [Action(A_HOLD, band=obs.band, evidence_key=obs.key, reason="medium_band_holds")]
    s = replace(s, clr=())
    # re-alert: probability only, a new reading, risen by >= realert_delta
    if (
        _uses_p(obs)
        and s.last_alert_p is not None
        and obs.p >= s.last_alert_p + cfg.realert_delta - 1e-9
        and (live_new or obs.kind == "forecast")
    ):
        return _try_alert(s, obs, cfg, ALERTED)
    return s, [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=obs.key, reason="alerted_holds")]


def step(
    state: AlertState, obs: Observation, cfg: AlertConfig = AlertConfig()
) -> Tuple[AlertState, List[Action]]:
    """Advance the machine by one observation. Returns (new_state, actions).

    new_state.version is incremented iff anything in the state changed, so the caller can
    persist with a conditional update on the old version.
    """
    if state.state == CLOSED:
        return state, [Action(A_NO_SIGNAL, reason="closed")]

    live_new, fc_new = new_evidence(state.last_basis, obs.basis)
    if obs.kind == "live":
        is_new = live_new or fc_new
    elif obs.kind == "forecast":
        is_new = fc_new
    else:
        is_new = live_new or fc_new
    key = obs.key
    if not is_new:
        return state, [Action(A_NO_NEW_EVIDENCE, evidence_key=key)]

    # consume the evidence: remember the basis whatever happens next
    consumed = replace(state, last_basis=obs.basis, last_key=key, last_p=obs.p, last_band=obs.band)

    if state.state == PENDING:
        ns, acts = consumed, [Action(A_NOT_CONFIRMED, evidence_key=key)]
    elif obs.kind not in ("live", "forecast") or obs.evidence_level == "facts" or not (_uses_p(obs) or _uses_band(obs)):
        ns, acts = consumed, [Action(A_NO_SIGNAL, evidence_key=key, reason=f"kind={obs.kind},level={obs.evidence_level}")]
    elif not obs.fresh:
        ns, acts = consumed, [Action(A_STALE_HOLD, p=obs.p, band=obs.band, evidence_key=key)]
    elif state.state == WATCHING:
        if _is_elevating(obs, cfg):
            ns, acts = _enter_elevated(consumed, obs, cfg, WATCHING, live_new)
        else:
            ns, acts = consumed, [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=key, reason="watching_holds")]
    elif state.state == ELEVATED:
        ns, acts = _on_elevated(consumed, obs, cfg, live_new)
    elif state.state == ALERTED:
        ns, acts = _on_alerted(consumed, obs, cfg, live_new)
    elif state.state == CLEARED:
        if _is_elevating(obs, cfg):
            ns, acts = _enter_elevated(consumed, obs, cfg, CLEARED, live_new)
        else:
            ns, acts = consumed, [Action(A_HOLD, p=obs.p, band=obs.band, evidence_key=key, reason="cleared_holds")]
    else:  # pragma: no cover
        raise ValueError(f"unknown state {state.state!r}")

    if ns != state:
        ns = replace(ns, version=state.version + 1)
    return ns, acts
