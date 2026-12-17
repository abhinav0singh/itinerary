"""The contract between the serving Lambdas and any prediction engine (pure dataclasses).

The backend builds a ``Query`` per journey and calls ``engine.predict(query)``. Two
engines exist:
  * ``baseline`` (A8 vertical slice): last-7-run median delays + the B1 slack logistic,
    implemented in services/common/fogcommon/engine.py from a JSON model file;
  * ``fare``: provided by the model package as ``fare.serving.load_engine(manifest,
    model_dir) -> Engine`` (LightGBM per horizon + paired residual simulation +
    calibration). It must accept this Query and return this Prediction.

The engine returns a *calibrated* probability (or None) and per-leg delay ranges. It does
not decide what is displayed: the evidence ladder (fare/ladder.py) does that from the
manifest's gate outcomes and the pair's label quality.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional, Protocol


@dataclass(frozen=True)
class LiveInput:
    delay_min: int
    age_min: float
    fresh: bool
    station: Optional[str] = None  # last reported station
    hrs_to_change: Optional[float] = None  # scheduled hours from that station to the change station


@dataclass(frozen=True)
class LegQuery:
    leg: int  # 1 or 2
    train: str
    start_date: date
    category: Optional[str]
    at: str  # change station code
    event: str  # 'arrival' (leg 1) or 'departure' (leg 2)
    scheduled: datetime  # scheduled time of that event, aware (IST)
    origin_is_at: bool  # leg 2 originates at the change station (exact label)
    distance_from_origin_km: Optional[float]
    live: Optional[LiveInput]  # None unless fresh live state may be used (H0 only)


@dataclass(frozen=True)
class Query:
    t: datetime  # prediction time (aware)
    horizon: str  # H0 | H1 | H3
    legs: List[LegQuery]
    slack_min: int
    mct_min: int
    pair_id: str  # "<leg1>-<leg2>-<change>"
    fog_score: Optional[float] = None  # max proxy score over both legs' night windows, or None (no-weather variant)
    fog_score_by_leg: List[Optional[float]] = field(default_factory=list)


@dataclass(frozen=True)
class LegPrediction:
    p10: Optional[float]
    p50: Optional[float]
    p90: Optional[float]


@dataclass(frozen=True)
class Prediction:
    p_miss: Optional[float]  # calibrated probability of missing the connection
    legs: List[LegPrediction]
    variant: str  # primary | no_weather | h1_sameday | baseline | h0_live
    pair_known: bool = True  # False -> label quality 'insufficient' (A2)
    used_live: bool = False
    used_forecast: bool = False  # weather entered the prediction (else fog is display-only, R7)
    notes: List[str] = field(default_factory=list)


class Engine(Protocol):
    version: str

    def predict(self, q: Query) -> Prediction:  # pragma: no cover - protocol
        ...


class ModelUnavailable(Exception):
    """Raised at load or predict time when model files are missing or invalid: the API
    answers 503 with a clear message, never a guessed value."""
