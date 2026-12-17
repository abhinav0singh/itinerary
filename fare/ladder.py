"""Evidence ladder (V4 §8, V4.1 A2/A7/A10) and horizon/kind rules. Pure functions.

FARE shows, in order of evidence: a calibrated miss probability where calibration passed
on exact pairs; otherwise a Low/Medium/High band; otherwise the raw facts. It never shows
a number it cannot back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

LEVELS = ("facts", "band", "probability")  # ascending evidence

BAND_LOW_MAX = 0.2  # p < 0.2 -> low
BAND_HIGH_MIN = 0.5  # p > 0.5 -> high


def band_for(p: Optional[float]) -> Optional[str]:
    if p is None:
        return None
    if p < BAND_LOW_MAX:
        return "low"
    if p > BAND_HIGH_MIN:
        return "high"
    return "medium"


def _min_level(a: str, b: str) -> str:
    return a if LEVELS.index(a) <= LEVELS.index(b) else b


@dataclass(frozen=True)
class LadderInput:
    cap: str  # highest level the gates allow for the serving variant (from the model manifest)
    label_quality: str  # exact | approximate | insufficient
    timetable_verified: bool
    cancelled: bool = False
    p: Optional[float] = None  # calibrated probability from the engine, if any


@dataclass(frozen=True)
class LadderResult:
    level: str
    reason: str
    miss_probability: Optional[float]
    risk_band: Optional[str]
    warnings: List[str] = field(default_factory=list)


def resolve(x: LadderInput) -> LadderResult:
    if x.cap not in LEVELS:
        raise ValueError(f"bad cap {x.cap!r}")
    if x.cancelled:
        return LadderResult("facts", "train_cancelled", None, None, ["train_cancelled"])
    if not x.timetable_verified:
        return LadderResult("facts", "timetable_unverified", None, None, ["timetable_unverified"])
    if x.label_quality == "insufficient":
        return LadderResult("facts", "insufficient_history", None, None, ["no_history_for_pair"])
    if x.p is None:
        return LadderResult("facts", "no_prediction", None, None, [])

    level = x.cap
    reason = {"probability": "calibration_passed", "band": "calibration_failed_bands_only", "facts": "baseline_not_beaten"}[x.cap]
    warnings: List[str] = []
    if x.label_quality == "approximate":
        warnings.append("approximate_departure_label")
        if LEVELS.index(level) > LEVELS.index("band"):
            level, reason = "band", "approximate_label"
    if level == "probability":
        return LadderResult(level, reason, round(float(x.p), 3), band_for(x.p), warnings)
    if level == "band":
        return LadderResult(level, reason, None, band_for(x.p), warnings)
    return LadderResult("facts", reason, None, None, warnings)


# ---------------------------------------------------------------------- horizons


def horizon(t: datetime, connection_time: datetime) -> str:
    """Δ = time to the connection (leg 2's scheduled departure at the change station).
    H0: Δ <= 720 min (the window in which live state is used, A3/A4); H1: Δ <= 72 h;
    H3 beyond. Same rule as the baseline/FARE engines and replay."""
    minutes = (connection_time - t).total_seconds() / 60.0
    if minutes <= 720:
        return "H0"
    if minutes <= 72 * 60:
        return "H1"
    return "H3"


def observation_kind(delta_min: float, used_live: bool) -> str:
    """Alert evidence kind (A3): 'live' within 12 h when live state was used; 'forecast'
    within 48 h otherwise (incl. 'H1 at same-day times'); 'none' beyond 48 h."""
    if delta_min < 12 * 60 and used_live:
        return "live"
    if delta_min < 48 * 60:
        return "forecast"
    return "none"


def live_deadline_min(delta_min: float) -> Optional[int]:
    """A4 hard freshness deadline for a live reading, by time to connection Δ.
    Delegates to fare.polling so serving, poller and replay share one table."""
    from fare import polling

    d = polling.hard_deadline(delta_min)
    return None if d is None else int(d)


def live_is_fresh(age_min: Optional[float], delta_min: float) -> bool:
    from fare import polling

    return polling.is_fresh(age_min, delta_min)
