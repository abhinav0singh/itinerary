"""forecast_cache table (V4.1 A7 contract).

pk  point_id
sk  "<refresh_id>#<valid_time UTC ISO>"   (hourly)
attrs: temp_c, rh, dewpoint_c, wind_ms, cloud_low_pct, weather_code, model,
       forecast_issue_time (nullable), forecast_fetch_time, lead_hours, ttl (72 h)

A refresh is *complete* only if all corridor points have every hour from the fetch hour
to +48 h. Only complete refreshes are promoted (ledger feed#forecast.last_complete_*);
a partial one is stored but never served. Serving falls back to the previous complete
refresh while it is under 12 h old, and to the no-weather variant after that.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from boto3.dynamodb.conditions import Key

from fare.evidence import forecast_content_hash
from fare.timesem import IST, Age, forecast_age, forecast_freshness, parse, to_utc_iso
from fogcommon import aws

VARS = ("temp_c", "rh", "dewpoint_c", "wind_ms", "cloud_low_pct", "weather_code")
COVERAGE_H = 48
TTL_H = 72


def refresh_id_for(fetch_time: datetime) -> str:
    from fare.timesem import UTC

    return fetch_time.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _dec(v):
    if v is None:
        return None
    if isinstance(v, float):
        return Decimal(str(round(v, 3)))
    return v


def coverage_ok(rows_by_point: Dict[str, List[dict]], point_ids: List[str], fetch_time: datetime) -> bool:
    start = fetch_time.replace(minute=0, second=0, microsecond=0)
    need = {to_utc_iso(start + timedelta(hours=h)) for h in range(COVERAGE_H + 1)}
    for p in point_ids:
        have = {r["valid_time"] for r in rows_by_point.get(p, []) if all(r.get(v) is not None for v in ("rh", "dewpoint_c", "wind_ms"))}
        if not need <= have:
            return False
    return True


class ForecastStore:
    def __init__(self, table_name: str):
        self.table_name = table_name

    @property
    def table(self):
        return aws.table(self.table_name)

    def write_refresh(self, refresh_id: str, rows_by_point: Dict[str, List[dict]], fetch_time: datetime, issue_time: Optional[datetime]) -> int:
        ttl = int((fetch_time + timedelta(hours=TTL_H)).timestamp())
        n = 0
        with self.table.batch_writer(overwrite_by_pkeys=["point_id", "sk"]) as bw:
            for pid, rows in rows_by_point.items():
                for r in rows:
                    vt = parse(r["valid_time"])
                    ref = issue_time or fetch_time
                    item = {
                        "point_id": pid,
                        "sk": f"{refresh_id}#{r['valid_time']}",
                        "valid_time": r["valid_time"],
                        "forecast_fetch_time": to_utc_iso(fetch_time),
                        "forecast_issue_time": to_utc_iso(issue_time) if issue_time else None,
                        "lead_hours": int((vt - ref).total_seconds() // 3600),
                        "model": r.get("model", "best_match"),
                        "ttl": ttl,
                        **{v: _dec(r.get(v)) for v in VARS},
                    }
                    bw.put_item(Item={k: v for k, v in item.items() if v is not None})
                    n += 1
        return n

    def rows(self, point_id: str, refresh_id: str, start: datetime, end: datetime) -> List[dict]:
        r = self.table.query(
            KeyConditionExpression=Key("point_id").eq(point_id)
            & Key("sk").between(f"{refresh_id}#{to_utc_iso(start)}", f"{refresh_id}#{to_utc_iso(end)}")
        )
        return r.get("Items", [])


@dataclass(frozen=True)
class ServingForecast:
    refresh_id: Optional[str]
    fetch_time: Optional[str]
    issue_time: Optional[str]
    age: Age
    freshness: str  # fresh | aging | stale


def serving(feed: dict, now: datetime) -> ServingForecast:
    rid = feed.get("last_complete_refresh_id")
    fetched = feed.get("last_complete_fetch_time")
    issued = feed.get("last_complete_issue_time")
    age = forecast_age(now, issued, fetched)
    return ServingForecast(rid, fetched, issued, age, forecast_freshness(age) if rid else "stale")


# ------------------------------------------------------------------ fog proxy features


def night_window(night_of: datetime) -> tuple[datetime, datetime]:
    """The 20:00-10:00 IST window starting on the IST date of ``night_of``."""
    d = night_of.astimezone(IST).date()
    start = datetime(d.year, d.month, d.day, 20, 0, tzinfo=IST)
    return start, start + timedelta(hours=14)


def night_features(rows: List[dict]) -> Optional[dict]:
    """Aggregate one point's hourly rows over one 20:00-10:00 IST night into the fog-proxy
    inputs, exactly as the model pipeline trained them (fare.fogproxy.night_features):
    dewpoint_spread_min (deg C), rh_max (%), wind_min (km/h; the cache stores m/s),
    fog_code_any (weather code 45/48), plus low_cloud_max for older manifests.
    At least 12 of the 14 hours must be present."""
    vals = [r for r in rows if r.get("rh") is not None and r.get("dewpoint_c") is not None and r.get("temp_c") is not None]
    if len(vals) < 12:
        return None
    f = lambda r, k: float(r[k]) if r.get(k) is not None else None  # noqa: E731
    spread = [f(r, "temp_c") - f(r, "dewpoint_c") for r in vals]
    winds_kmh = [f(r, "wind_ms") * 3.6 for r in vals if r.get("wind_ms") is not None]
    clouds = [f(r, "cloud_low_pct") for r in vals if r.get("cloud_low_pct") is not None]
    codes = [int(r["weather_code"]) for r in vals if r.get("weather_code") is not None]
    return {
        "dewpoint_spread_min": min(spread),
        "rh_max": max(f(r, "rh") for r in vals),
        "wind_min": min(winds_kmh) if winds_kmh else None,
        "low_cloud_max": max(clouds) if clouds else 0.0,
        "fog_code_any": 1.0 if any(c in (45, 48) for c in codes) else 0.0,
    }


def content_hash(rows: List[dict]) -> str:
    keep = ("point_id", "valid_time") + VARS
    return forecast_content_hash([{k: r.get(k) for k in keep} for r in rows])
