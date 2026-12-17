"""A3 evidence keys: alerts count new evidence, not re-evaluations.

An evaluation's evidence key is a hash of
  * the provider report time of each leg's latest live reading,
  * the forecast content hash, plus the forecast issue time when the provider exposes it,
  * the model version.

Two evaluations are distinct observations only if their keys differ because of a new
live reading or a new forecast issue. A model-version change alone never counts, so
``new_evidence`` deliberately ignores it.

If RailRadar exposes no provider report time (experiment E2), the poller stores, as the
reading's ``provider_report_time`` stand-in, the receipt time of the *first* poll that
returned that reading's content. Re-polling an unchanged reading therefore keeps the same
value and is never new evidence. Replay uses the simulated report time directly.

This module is pure (no I/O) and is shared by production (services/) and replay.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping, Optional, Tuple

__all__ = [
    "EvidenceBasis",
    "evidence_key",
    "new_evidence",
    "forecast_content_hash",
    "latest_live_report_time",
]


@dataclass(frozen=True)
class EvidenceBasis:
    """The inputs that make an evaluation a distinct observation.

    live_report_times: one entry per leg, ISO 8601 with offset, or None when that leg
        has no live reading in use.
    forecast_content_hash: content hash of the forecast values the model used, or None
        when no forecast was used (no-weather variant).
    forecast_issue_time: the provider's model run time when exposed (E3), else None.
    """

    live_report_times: Tuple[Optional[str], ...] = ()
    forecast_content_hash: Optional[str] = None
    forecast_issue_time: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["live_report_times"] = list(self.live_report_times)
        return d

    @classmethod
    def from_dict(cls, d: Optional[Mapping[str, Any]]) -> "EvidenceBasis":
        if not d:
            return cls()
        return cls(
            live_report_times=tuple(d.get("live_report_times") or ()),
            forecast_content_hash=d.get("forecast_content_hash"),
            forecast_issue_time=d.get("forecast_issue_time"),
        )


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def evidence_key(basis: EvidenceBasis, model_version: str) -> str:
    """Hash of the basis plus model version (A3). 16 hex chars is plenty at this scale.

    The model version is part of the key so logs show which model produced an
    evaluation, but ``new_evidence`` (not key equality) decides distinctness.
    """
    return _digest({"basis": basis.to_dict(), "model_version": model_version})[:16]


def new_evidence(
    prev: Optional[EvidenceBasis], cur: EvidenceBasis
) -> Tuple[bool, bool]:
    """Return (live_changed, forecast_changed) between two bases; model version ignored.

    live_changed: some leg has a live reading whose report time differs from before
        (a leg losing its reading, i.e. going to None, is not new evidence).
    forecast_changed: the forecast content hash differs (a re-fetch with identical
        values is not new evidence, even if the issue time is unknown).
    """
    if prev is None:
        live = any(t is not None for t in cur.live_report_times)
        fc = cur.forecast_content_hash is not None
        return live, fc

    live_changed = False
    n = max(len(prev.live_report_times), len(cur.live_report_times))
    for i in range(n):
        p = prev.live_report_times[i] if i < len(prev.live_report_times) else None
        c = cur.live_report_times[i] if i < len(cur.live_report_times) else None
        if c is not None and c != p:
            live_changed = True
            break

    forecast_changed = (
        cur.forecast_content_hash is not None
        and cur.forecast_content_hash != prev.forecast_content_hash
    )
    return live_changed, forecast_changed


def forecast_content_hash(rows: Iterable[Mapping[str, Any]]) -> str:
    """Content hash of forecast rows (A7). Order-independent; ignores fetch metadata.

    Each row should carry point_id, valid_time and the variable values. Keys named
    ``forecast_fetch_time``/``fetched_at``/``ttl`` are excluded so that a re-fetch with
    identical values yields the identical hash.
    """
    skip = {"forecast_fetch_time", "fetched_at", "ttl", "content_hash", "refresh_id"}
    norm = []
    for r in rows:
        norm.append({k: _norm_value(v) for k, v in r.items() if k not in skip})
    norm.sort(key=lambda r: (str(r.get("point_id")), str(r.get("valid_time"))))
    return _digest(norm)[:16]


def _norm_value(v: Any) -> Any:
    # DynamoDB returns Decimal; floats from the provider. Normalise both to rounded floats
    # so the same forecast hashes the same whichever path it came through.
    try:
        from decimal import Decimal

        if isinstance(v, Decimal):
            v = float(v)
    except Exception:  # pragma: no cover
        pass
    if isinstance(v, float):
        return round(v, 3)
    return v


def latest_live_report_time(basis: EvidenceBasis) -> Optional[str]:
    """Newest non-null live report time across legs, compared as instants."""
    from fare.timesem import parse

    times = [t for t in basis.live_report_times if t]
    if not times:
        return None
    return max(times, key=lambda s: parse(s))
