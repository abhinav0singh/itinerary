"""The contract between the replay engine (and the risk Lambda) and any model.

FARE, the baselines and the replay reference model all implement
:class:`RiskModel`. The replay engine builds an :class:`EvalContext` that holds
only what was knowable at prediction time ``t``; a model must not reach around it.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Iterable, Literal, Protocol, Sequence, runtime_checkable

from .timeutil import require_aware, to_iso

Band = Literal["low", "medium", "high"]
EvidenceLevel = Literal["probability", "band", "facts"]
Horizon = Literal["H0", "H1", "H3"]
LabelQuality = Literal["exact", "approximate", "insufficient"]

MCT_MIN = 30  # minimum connection time m (V4)

# V4 evidence ladder band cut-offs: Low < 0.2, Medium 0.2-0.5, High > 0.5
BAND_LOW_MAX = 0.2
BAND_HIGH_MIN = 0.5


def band_for(p: float | None) -> Band | None:
    if p is None:
        return None
    if p < BAND_LOW_MAX:
        return "low"
    if p > BAND_HIGH_MIN:
        return "high"
    return "medium"


@dataclass(frozen=True)
class StopEvent:
    """One row of the stop_events table (Phase 1 contract)."""
    train_number: str          # 5-char string
    start_date: date
    seq: int
    station_code: str
    sched_arr: datetime | None
    sched_dep: datetime | None
    act_arr: datetime | None
    act_dep: datetime | None
    arr_delay_min: float | None = None
    dep_delay_min: float | None = None
    reported: bool | None = None
    source: str = "unknown"
    category: str | None = None

    @property
    def run_key(self) -> tuple[str, date]:
        return (self.train_number, self.start_date)

    def events(self) -> list[tuple[str, datetime, datetime, float]]:
        """(kind, sched_time, actual_time, delay_min) for each actual event."""
        out = []
        for kind, s, a in (("arr", self.sched_arr, self.act_arr), ("dep", self.sched_dep, self.act_dep)):
            if s is not None and a is not None:
                out.append((kind, s, a, (a - s).total_seconds() / 60.0))
        return out


@dataclass(frozen=True)
class Leg:
    train_number: str
    start_date: date
    board_station: str
    alight_station: str


@dataclass(frozen=True)
class Journey:
    """A two-leg journey from the frozen population, on one service date."""
    pair_id: str
    service_date: date                 # leg-2 start date (split key)
    change_station: str
    leg1: Leg
    leg2: Leg
    sched_arr_change: datetime         # leg 1 scheduled arrival at change
    sched_dep_change: datetime         # leg 2 scheduled departure at change
    label_quality: LabelQuality

    def __post_init__(self):
        require_aware(self.sched_arr_change, "sched_arr_change")
        require_aware(self.sched_dep_change, "sched_dep_change")

    @property
    def sched_slack_min(self) -> float:
        return (self.sched_dep_change - self.sched_arr_change).total_seconds() / 60.0

    @property
    def connection_time(self) -> datetime:
        """A4/A3: polling and alerting stop when this passes."""
        return self.sched_dep_change

    def to_json(self) -> dict:
        return {
            "pair_id": self.pair_id,
            "service_date": self.service_date.isoformat(),
            "change_station": self.change_station,
            "legs": [
                {"leg": i + 1, "train": l.train_number, "start_date": l.start_date.isoformat(),
                 "from": l.board_station, "to": l.alight_station}
                for i, l in enumerate((self.leg1, self.leg2))
            ],
            "sched_arr_change": to_iso(self.sched_arr_change),
            "sched_dep_change": to_iso(self.sched_dep_change),
            "sched_slack_min": self.sched_slack_min,
            "label_quality": self.label_quality,
        }


@dataclass(frozen=True)
class LiveReading:
    """What the poller holds for one train at time t (A5 semantics)."""
    train_number: str
    station_code: str
    seq: int
    event: Literal["arr", "dep"]
    delay_min: float
    provider_report_time: datetime | None
    receipt_time: datetime
    age_min: float
    age_basis: Literal["since_report", "since_received"]
    fresh: bool

    def to_json(self) -> dict:
        d = asdict(self)
        d["provider_report_time"] = to_iso(self.provider_report_time)
        d["receipt_time"] = to_iso(self.receipt_time)
        return d


@dataclass(frozen=True)
class ForecastSnapshot:
    issue_time: datetime | None
    fetch_time: datetime
    content_hash: str
    values: dict = field(default_factory=dict, hash=False, compare=False)
    age_basis: Literal["since_issued", "since_fetched"] = "since_fetched"

    def age_min(self, t: datetime) -> float:
        ref = self.issue_time if self.issue_time is not None else self.fetch_time
        return (t - ref).total_seconds() / 60.0


class HistoryIndex:
    """Stop events indexed once by (train, station) for fast point-in-time lookups."""

    def __init__(self, stop_events: Iterable[StopEvent]):
        from collections import defaultdict
        idx: dict = defaultdict(list)
        for r in stop_events:
            times = [a for a in (r.act_arr, r.act_dep) if a is not None]
            if times:
                idx[(r.train_number, r.station_code)].append((r.start_date, max(times), r))
        for v in idx.values():
            v.sort(key=lambda x: x[0])
        self._idx = dict(idx)
        arr = [(r.act_arr, r) for v in self._idx.values() for _, _, r in v
               if r.act_arr is not None and r.sched_arr is not None]
        arr.sort(key=lambda x: x[0])
        self._arr_rows = [r for _, r in arr]
        self._arr_times = [a for a, _ in arr]

    def rows(self, train_number: str, station_code: str | None):
        if station_code is not None:
            return self._idx.get((train_number, station_code), [])
        return sorted((x for (tr, _), v in self._idx.items() if tr == train_number for x in v),
                      key=lambda x: x[0])


class HistoryView:
    """Point-in-time access to past stop events.

    Returns only events whose actual time is strictly before ``t``, never the runs
    being replayed (those reach the model only through the simulated feed), and never a
    later run of the same train.
    """

    def __init__(self, stop_events, t: datetime, exclude_runs: Sequence[tuple[str, date]] = ()):
        self._t = require_aware(t, "t")
        self._exclude = set(exclude_runs)
        self._index = stop_events if isinstance(stop_events, HistoryIndex) else HistoryIndex(stop_events)

    def events(self, train_number: str, station_code: str | None = None) -> list[StopEvent]:
        cut = min((sd for tr, sd in self._exclude if tr == train_number), default=None)
        out = []
        for sd, last_t, r in self._index.rows(train_number, station_code):
            if cut is not None and sd >= cut:
                continue  # never this run or a later run of the same train
            if last_t < self._t:
                out.append(r)
        return out

    def arrivals_between(self, t0: datetime, station: str | None = None) -> list[float]:
        """Arrival delays (min) of all trains with t0 < actual arrival < t, optionally at one
        station; replayed runs and later runs of the same trains are excluded."""
        from bisect import bisect_left, bisect_right
        idx = self._index
        lo = bisect_right(idx._arr_times, require_aware(t0, "t0"))
        hi = bisect_left(idx._arr_times, self._t)
        cuts: dict[str, date] = {}
        for tr, sd in self._exclude:
            cuts[tr] = min(sd, cuts.get(tr, sd))
        out = []
        for r in idx._arr_rows[lo:hi]:
            if station is not None and r.station_code != station:
                continue
            c = cuts.get(r.train_number)
            if c is not None and r.start_date >= c:
                continue
            out.append((r.act_arr - r.sched_arr).total_seconds() / 60.0)
        return out

    def last_n_delays(self, train_number: str, station_code: str, kind: str = "arr", n: int = 7) -> list[float]:
        vals = []
        for r in self.events(train_number, station_code):
            for k, _, _, d in r.events():
                if k == kind:
                    vals.append(d)
        return vals[-n:]


@dataclass(frozen=True)
class EvalContext:
    t: datetime
    journey: Journey
    live: tuple[LiveReading | None, LiveReading | None]
    forecast: ForecastSnapshot | None
    history: HistoryView

    @property
    def delta_min(self) -> float:
        return (self.journey.connection_time - self.t).total_seconds() / 60.0


@dataclass(frozen=True)
class LegRange:
    delay_p10: float | None
    delay_p50: float | None
    delay_p90: float | None


@dataclass(frozen=True)
class RiskOutput:
    horizon: Horizon
    used_live: bool
    used_forecast: bool
    evidence_level: EvidenceLevel
    p: float | None                 # only when evidence_level == "probability"
    band: Band | None               # None only when evidence_level == "facts"
    legs: tuple[LegRange, LegRange]
    model_version: str
    p_internal: float | None = None  # raw score, never shown; used for polling priority
    warnings: tuple[str, ...] = ()
    # inputs the model actually used for this output (diagnostics only; not in to_json):
    # 'leg1_live', 'leg2_live', 'history', 'stress'
    inputs_used: tuple[str, ...] = ()

    def __post_init__(self):
        if self.evidence_level != "probability" and self.p is not None:
            raise ValueError("p must be None unless evidence_level is 'probability'")
        if self.evidence_level == "facts" and self.band is not None:
            raise ValueError("band must be None when evidence_level is 'facts'")

    def to_json(self) -> dict:
        return {
            "horizon": self.horizon,
            "used_live": self.used_live,
            "used_forecast": self.used_forecast,
            "evidence_level": self.evidence_level,
            "miss_probability": self.p,
            "risk_band": self.band,
            "legs": [asdict(l) for l in self.legs],
            "model_version": self.model_version,
            "warnings": list(self.warnings),
        }


@runtime_checkable
class RiskModel(Protocol):
    version: str

    def evaluate(self, ctx: EvalContext) -> RiskOutput: ...
