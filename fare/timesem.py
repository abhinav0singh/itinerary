"""A5 time semantics, shared by production services and replay.

Seven timestamps stay apart everywhere: event_time, provider_report_time, receipt_time,
forecast_issue_time, forecast_fetch_time, valid_time, prediction_time (t). All are stored
in UTC as ISO 8601 with an explicit offset and shown in IST.

Age definitions (the response says which one it used):
  live reading:  t - provider_report_time        basis "since_report"
                 t - receipt_time (no provider field)   basis "since_received"
  forecast:      t - forecast_issue_time          basis "since_issued"
                 t - forecast_fetch_time (no issue time) basis "since_fetched"
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, Union

__all__ = [
    "UTC",
    "IST",
    "parse",
    "to_utc_iso",
    "to_ist_iso",
    "now_utc",
    "Age",
    "live_age",
    "forecast_age",
    "forecast_freshness",
]

UTC = timezone.utc
IST = timezone(timedelta(hours=5, minutes=30), name="IST")

TimeLike = Union[str, datetime]


def parse(value: Optional[TimeLike]) -> Optional[datetime]:
    """Parse an ISO 8601 string (or pass through a datetime). Naive input is rejected:
    every stored time must carry its offset (A5)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        s = value.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"naive timestamp not allowed: {value!r}")
    return dt


def to_utc_iso(value: TimeLike) -> str:
    dt = parse(value)
    assert dt is not None
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def to_ist_iso(value: TimeLike) -> str:
    dt = parse(value)
    assert dt is not None
    return dt.astimezone(IST).isoformat(timespec="seconds")


def now_utc() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Age:
    minutes: Optional[float]
    basis: str  # since_report | since_received | since_issued | since_fetched | unknown

    def to_dict(self) -> dict:
        return {
            "age_min": None if self.minutes is None else round(self.minutes, 1),
            "age_basis": self.basis,
        }


def _minutes(t: datetime, ref: datetime) -> float:
    return (t - ref).total_seconds() / 60.0


def live_age(
    t: TimeLike,
    provider_report_time: Optional[TimeLike],
    receipt_time: Optional[TimeLike],
) -> Age:
    tt = parse(t)
    rep = parse(provider_report_time)
    if rep is not None:
        return Age(_minutes(tt, rep), "since_report")
    rec = parse(receipt_time)
    if rec is not None:
        return Age(_minutes(tt, rec), "since_received")
    return Age(None, "unknown")


def forecast_age(
    t: TimeLike,
    forecast_issue_time: Optional[TimeLike],
    forecast_fetch_time: Optional[TimeLike],
) -> Age:
    tt = parse(t)
    iss = parse(forecast_issue_time)
    if iss is not None:
        return Age(_minutes(tt, iss), "since_issued")
    fet = parse(forecast_fetch_time)
    if fet is not None:
        return Age(_minutes(tt, fet), "since_fetched")
    return Age(None, "unknown")


def forecast_freshness(age: Age) -> str:
    """A10 forecast rule: fresh up to 6 h; 6-12 h 'aging' (used, labelled);
    over 12 h or unknown: 'stale' (the no-weather variant serves)."""
    if age.minutes is None:
        return "stale"
    if age.minutes <= 6 * 60:
        return "fresh"
    if age.minutes <= 12 * 60:
        return "aging"
    return "stale"
