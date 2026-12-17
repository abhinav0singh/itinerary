"""Simulated live feed (V4 'Historical replay engine', V4.1 A1 and A5).

Each actual stop event e (time a_e) becomes visible at the provider at
provider_report_time v_e = a_e + L_e, with L_e drawn from the scenario's latency
distribution; with probability q the whole stop is never reported.

Draws are a deterministic function of (seed, scenario, train, start_date, seq,
kind), so a given train run produces the same feed in every journey that uses it,
and a fixed seed reproduces the feed exactly.
"""
from __future__ import annotations

import hashlib
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Iterable, Literal, Sequence

from .model_api import StopEvent

DEFAULT_SEEDS = (101, 202, 303, 404, 505)


def stable_uniform(seed: int, *parts) -> float:
    """Uniform [0, 1) from a SHA-256 of the seed and key parts (order-independent of call order)."""
    h = hashlib.sha256(("|".join([str(seed), *map(str, parts)])).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


@dataclass(frozen=True)
class LatencyDist:
    kind: Literal["uniform", "empirical"]
    lo: float = 5.0
    hi: float = 30.0
    samples: tuple[float, ...] = ()
    label: str = "placeholder (V4: uniform 5-30 min until E2 is measured)"

    def draw(self, u: float) -> float:
        if self.kind == "uniform":
            return self.lo + (self.hi - self.lo) * u
        if not self.samples:
            raise ValueError("empirical latency needs samples")
        s = sorted(self.samples)
        return s[min(int(u * len(s)), len(s) - 1)]

    def to_json(self) -> dict:
        d = {"kind": self.kind, "label": self.label}
        if self.kind == "uniform":
            d.update(lo_min=self.lo, hi_min=self.hi)
        else:
            d.update(n_samples=len(self.samples))
        return d

    @staticmethod
    def uniform(lo: float, hi: float, label: str) -> "LatencyDist":
        return LatencyDist("uniform", lo, hi, (), label)

    @staticmethod
    def empirical(samples: Sequence[float], label: str = "E2 measured RailRadar latency") -> "LatencyDist":
        return LatencyDist("empirical", samples=tuple(float(x) for x in samples), label=label)


@dataclass(frozen=True)
class Scenario:
    name: Literal["base", "slow", "patchy", "degraded"]
    latency: LatencyDist
    q: float
    q_source: str

    def to_json(self) -> dict:
        return {"name": self.name, "latency": self.latency.to_json(),
                "missing_report_share": self.q, "q_source": self.q_source}


def make_scenarios(measured_q: float, q_source: str, base_latency: LatencyDist | None = None) -> dict[str, Scenario]:
    """The four feed scenarios of V4.1 A1."""
    base_lat = base_latency or LatencyDist.uniform(5, 30, "placeholder (V4: uniform 5-30 min until E2 is measured)")
    slow_lat = LatencyDist.uniform(15, 60, "A1 slow feed: uniform 15-60 min")
    return {
        "base": Scenario("base", base_lat, measured_q, q_source),
        "slow": Scenario("slow", slow_lat, measured_q, q_source),
        "patchy": Scenario("patchy", base_lat, min(1.0, measured_q + 0.2), f"{q_source} + 0.2"),
        "degraded": Scenario("degraded", slow_lat, 0.5, "A1 degraded: fixed 0.5"),
    }


def measure_missing_share(rows: Iterable[StopEvent], stations: set[str] | None = None) -> tuple[float, int]:
    """q = share of reported == False among corridor stop rows that carry the flag (NTES config)."""
    n = miss = 0
    for r in rows:
        if r.reported is None or (stations is not None and r.station_code not in stations):
            continue
        n += 1
        miss += (not r.reported)
    if n == 0:
        raise ValueError("no rows with a reported flag; cannot measure q")
    return miss / n, n


_KIND_ORDER = {"arr": 0, "dep": 1}


@dataclass(frozen=True)
class FeedEvent:
    train_number: str
    start_date: date
    seq: int
    station_code: str
    kind: Literal["arr", "dep"]
    sched_time: datetime
    event_time: datetime            # A5 event_time (dataset actual)
    delay_min: float
    reported: bool
    latency_min: float | None
    provider_report_time: datetime | None  # None when never reported

    @property
    def order(self) -> tuple[int, int]:
        return (self.seq, _KIND_ORDER[self.kind])


def simulate_run(stops: Sequence[StopEvent], scenario: Scenario, seed: int) -> list[FeedEvent]:
    out: list[FeedEvent] = []
    for s in stops:
        missing = stable_uniform(seed, scenario.name, "miss", s.train_number, s.start_date, s.seq) < scenario.q
        for kind, sched, act, delay in s.events():
            if missing:
                out.append(FeedEvent(s.train_number, s.start_date, s.seq, s.station_code, kind, sched, act,
                                     delay, False, None, None))
                continue
            lat = scenario.latency.draw(stable_uniform(seed, scenario.name, "lat", s.train_number,
                                                       s.start_date, s.seq, kind))
            lat = round(lat * 60) / 60  # whole seconds
            out.append(FeedEvent(s.train_number, s.start_date, s.seq, s.station_code, kind, sched, act,
                                 delay, True, lat, act + timedelta(minutes=lat)))
    out.sort(key=lambda e: e.order)
    return out


@dataclass
class ProviderFeed:
    """What the provider (RailRadar) would answer for one train run at time tau.

    The provider returns the train's most advanced reported position. Events whose
    provider_report_time is after tau do not exist yet: this is the no-future-leak
    boundary for the live lane.
    """
    events: list[FeedEvent]
    _by_report: list[tuple[datetime, FeedEvent]] = field(init=False, repr=False)
    _times: list[datetime] = field(init=False, repr=False)

    def __post_init__(self):
        rep = [(e.provider_report_time, e) for e in self.events if e.reported]
        rep.sort(key=lambda x: x[0])
        self._by_report = rep
        self._times = [t for t, _ in rep]

    def visible(self, tau: datetime) -> list[FeedEvent]:
        return [e for _, e in self._by_report[: bisect_right(self._times, tau)]]

    def latest(self, tau: datetime) -> FeedEvent | None:
        vis = self.visible(tau)
        return max(vis, key=lambda e: e.order) if vis else None
