"""A5 time helpers shared by replay and production.

All datetimes are timezone-aware. Storage/serialisation is UTC ISO 8601 with
offset; display is IST. Naive datetimes are rejected everywhere.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

UTC = timezone.utc
IST = timezone(timedelta(hours=5, minutes=30), name="IST")
TICK = timedelta(minutes=15)


def require_aware(dt: datetime, name: str = "datetime") -> datetime:
    if dt is None or dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise ValueError(f"{name} must be timezone-aware, got {dt!r}")
    return dt


def to_iso(dt: datetime | None) -> str | None:
    """Serialise as UTC ISO 8601 with explicit +00:00 offset (A5)."""
    if dt is None:
        return None
    return require_aware(dt).astimezone(UTC).isoformat()


def from_iso(s: str | None) -> datetime | None:
    if s is None:
        return None
    return require_aware(datetime.fromisoformat(s), s).astimezone(UTC)


def floor_tick(dt: datetime, tick: timedelta = TICK) -> datetime:
    dt = require_aware(dt).astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    n = (dt - epoch) // tick
    return epoch + n * tick


def ceil_tick(dt: datetime, tick: timedelta = TICK) -> datetime:
    f = floor_tick(dt, tick)
    return f if f == dt.astimezone(UTC) else f + tick


def minutes(td: timedelta) -> float:
    return td.total_seconds() / 60.0
