"""Forecast snapshots as replay would have seen them (A7 forecast cache contract).

Production ingests Open-Meteo every 3 h. Replay rebuilds what each 3-hourly fetch
would have returned from the archived-forecast table (lead days 0-2), so a new
fetch with identical values has the same content_hash and is *not* new evidence
(A3).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Protocol, Sequence

from .model_api import ForecastSnapshot
from .timeutil import UTC, floor_tick, to_iso

FETCH_EVERY = timedelta(hours=3)
COVER_HOURS = 48
PARTIAL_MAX_AGE = timedelta(hours=12)


class ForecastSource(Protocol):
    def snapshot(self, t: datetime) -> ForecastSnapshot | None: ...


class NullForecastSource:
    def snapshot(self, t: datetime) -> ForecastSnapshot | None:
        return None


def content_hash(values: dict) -> str:
    blob = json.dumps(values, sort_keys=True, separators=(",", ":"), default=str)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()[:32]


@dataclass(frozen=True)
class ArchivedRow:
    point_id: str
    valid_time: datetime     # hourly, aware
    lead_day: int            # 0, 1 or 2
    values: dict             # rh, dewpoint_c, temp_c, wind_ms, cloud_pct, weather_code, fog_risk...
    issue_time: datetime | None = None


class ArchivedForecastSource:
    """Replays the forecast cache from archived forecasts.

    At time t, the latest fetch is the last 3-hour boundary f <= t. The fetch holds,
    for each point and each hour v in [f, f+48h), the archived value whose lead day
    equals (date(v) - date(f)) in UTC. Incomplete fetches are 'partial': the previous
    complete fetch is used while under 12 h old, otherwise None (no-weather variant).
    """

    def __init__(self, rows: Iterable[ArchivedRow], points: Sequence[str], cover_hours: int = COVER_HOURS):
        self._idx: dict[tuple[str, datetime, int], ArchivedRow] = {}
        for r in rows:
            self._idx[(r.point_id, r.valid_time.astimezone(UTC), r.lead_day)] = r
        self.points = tuple(points)
        self.cover_hours = cover_hours
        self._cache: dict[datetime, ForecastSnapshot | None] = {}

    def _fetch(self, f: datetime) -> ForecastSnapshot | None:
        if f in self._cache:
            return self._cache[f]
        vals: dict[str, dict[str, dict]] = {}
        issue_times = set()
        complete = True
        for p in self.points:
            vals[p] = {}
            for h in range(self.cover_hours):
                v = f + timedelta(hours=h)
                lead = (v.date() - f.date()).days
                r = self._idx.get((p, v, lead))
                if r is None:
                    complete = False
                    continue
                vals[p][to_iso(v)] = dict(r.values, lead_day=lead)
                issue_times.add(r.issue_time)
        snap = None
        if complete:
            issue = max(issue_times) if issue_times and None not in issue_times else None
            snap = ForecastSnapshot(issue_time=issue, fetch_time=f, content_hash=content_hash(vals), values=vals,
                                    age_basis="since_issued" if issue else "since_fetched")
        self._cache[f] = snap
        return snap

    def snapshot(self, t: datetime) -> ForecastSnapshot | None:
        f = floor_tick(t, FETCH_EVERY)
        cur = f
        while f - cur < PARTIAL_MAX_AGE:
            s = self._fetch(cur)
            if s is not None:
                return s
            cur -= FETCH_EVERY
        return None


class FunctionForecastSource:
    """Test/synthetic helper: values = fn(fetch_time) -> dict (hash derived from values)."""

    def __init__(self, fn, issue_fn=None):
        self.fn = fn
        self.issue_fn = issue_fn

    def snapshot(self, t: datetime) -> ForecastSnapshot | None:
        f = floor_tick(t, FETCH_EVERY)
        vals = self.fn(f)
        if vals is None:
            return None
        issue = self.issue_fn(f) if self.issue_fn else None
        return ForecastSnapshot(issue_time=issue, fetch_time=f, content_hash=content_hash(vals), values=vals,
                                age_basis="since_issued" if issue else "since_fetched")
