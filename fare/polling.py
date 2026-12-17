"""A4 polling policy as pure functions, shared by the production poller and replay.

Replay uses the same planner to decide *when* each train is polled, so simulated
receipt_time (A5) includes polling delay exactly as production does.

Policies:
  * ``a4``        - full A4 scheduler (Developer plan).
  * ``free_tier`` - A10: only trains under 3 h from the connection, base intervals.
  * ``fixed_120`` - comparison baseline for the API-efficiency metric (V4).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Hashable, Literal, Sequence

from .timeutil import minutes

Policy = Literal["a4", "free_tier", "fixed_120"]

DELTA_MIN_CLAMP = 10.0
DELTA_MAX_CLAMP = 720.0
MIN_INTERVAL = 15.0

# (upper bound of Δ in minutes, base interval, hard freshness deadline)
# Δ in (180, 720] -> 120/180; (60, 180] -> 45/60; (0, 60] -> 15/20
_BANDS = ((60.0, 15.0, 20.0), (180.0, 45.0, 60.0), (720.0, 120.0, 180.0))

BAND_R = {"high": 1.0, "medium": 0.6, "low": 0.25}


def clamp_delta(delta_min: float) -> float:
    return max(DELTA_MIN_CLAMP, min(DELTA_MAX_CLAMP, delta_min))


def _band_row(delta_min: float):
    if delta_min <= 0:
        return None  # connection time passed: removed from polling
    for upper, interval, deadline in _BANDS:
        if delta_min <= upper:
            return interval, deadline
    return None  # more than 12 h: not polled, live state unused


def base_interval(delta_min: float) -> float | None:
    row = _band_row(delta_min)
    return row[0] if row else None


def hard_deadline(delta_min: float) -> float | None:
    row = _band_row(delta_min)
    return row[1] if row else None


def effective_interval(delta_min: float, p: float | None = None, band: str | None = None) -> float | None:
    """Base interval, halved (min 15) when band is Medium/High or 0.3 <= p <= 0.8."""
    base = base_interval(delta_min)
    if base is None:
        return None
    halve = band in ("medium", "high") or (p is not None and 0.3 <= p <= 0.8)
    return max(MIN_INTERVAL, base / 2) if halve else base


def is_fresh(age_min: float | None, delta_min: float) -> bool:
    """A reading is fresh while its age is within the hard deadline (A4/A10)."""
    if age_min is None:
        return False
    deadline = hard_deadline(delta_min)
    return deadline is not None and age_min <= deadline


def priority(delta_min: float, p: float | None, band: str | None, age_min: float | None,
             band_only: bool = False) -> float:
    """priority = 1 + 4u + 2r + 2s (A4). Always >= 1."""
    d = clamp_delta(delta_min)
    u = 1.0 - (d - DELTA_MIN_CLAMP) / (DELTA_MAX_CLAMP - DELTA_MIN_CLAMP)
    if band_only:
        r = BAND_R.get(band or "low", 0.25)
    else:
        r = max(p if p is not None else 0.0, 0.25)
    deadline = hard_deadline(delta_min) or (DELTA_MAX_CLAMP / 4)
    s = 0.0 if age_min is None else min(age_min / deadline, 2.0)
    return 1.0 + 4.0 * u + 2.0 * r + 2.0 * s


@dataclass
class TrainPollState:
    key: Hashable                      # e.g. "12345#2026-01-05"
    delta_min: float                   # time to its connection (sched + predicted delay)
    p: float | None = None             # internal score, may be unshown
    band: str | None = None
    band_only: bool = False
    last_poll: datetime | None = None
    reading_age_min: float | None = None  # age of latest reading (A5), None if none yet


@dataclass(frozen=True)
class PollDecision:
    key: Hashable
    reason: Literal["overdue", "due"]
    priority: float


@dataclass
class TickPlan:
    polls: list[PollDecision] = field(default_factory=list)
    skipped_budget: list[Hashable] = field(default_factory=list)

    @property
    def keys(self) -> list[Hashable]:
        return [d.key for d in self.polls]


def _is_due(now: datetime, tr: TrainPollState, interval: float) -> bool:
    if tr.last_poll is None:
        return True
    # tolerate sub-second drift between tick boundaries
    return minutes(now - tr.last_poll) >= interval - 1e-6


def plan_tick(now: datetime, trains: Sequence[TrainPollState], policy: Policy = "a4",
              tick_budget: int | None = None, hard_budget: int | None = None) -> TickPlan:
    """Decide which trains to poll this tick.

    A4: first every train past its hard deadline (by priority), then due trains by
    priority until ``tick_budget`` is spent. ``hard_budget`` models the global
    quota guard: no call at all beyond it, overdue included.
    """
    plan = TickPlan()
    overdue, due = [], []
    for tr in trains:
        if policy == "fixed_120":
            if 0 < tr.delta_min <= DELTA_MAX_CLAMP and _is_due(now, tr, 120.0):
                due.append(PollDecision(tr.key, "due", 1.0))
            continue
        if policy == "free_tier" and tr.delta_min > 180.0:
            continue
        interval = (base_interval(tr.delta_min) if policy == "free_tier"
                    else effective_interval(tr.delta_min, tr.p, tr.band))
        if interval is None:
            continue
        pr = priority(tr.delta_min, tr.p, tr.band, tr.reading_age_min, tr.band_only)
        deadline = hard_deadline(tr.delta_min)
        is_overdue = (tr.reading_age_min is not None and deadline is not None
                      and tr.reading_age_min > deadline and _is_due(now, tr, MIN_INTERVAL))
        if policy == "a4" and is_overdue:
            overdue.append(PollDecision(tr.key, "overdue", pr))
        elif _is_due(now, tr, interval):
            due.append(PollDecision(tr.key, "due", pr))

    overdue.sort(key=lambda d: -d.priority)
    due.sort(key=lambda d: -d.priority)
    spent = 0
    for d in overdue:
        if hard_budget is not None and spent >= hard_budget:
            plan.skipped_budget.append(d.key)
            continue
        plan.polls.append(d)
        spent += 1
    due_spent = 0
    for d in due:
        if (hard_budget is not None and spent >= hard_budget) or \
           (tick_budget is not None and due_spent >= tick_budget):
            plan.skipped_budget.append(d.key)
            continue
        plan.polls.append(d)
        spent += 1
        due_spent += 1
    return plan
