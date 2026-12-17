"""Forecast ingest Lambda (EventBridge, every 3 h).

Fetches hourly humidity, dew point, temperature, wind, low cloud and weather code for the
six corridor points from Open-Meteo in one request, stores them in forecast_cache under a
new refresh id, and promotes the refresh only if coverage is complete (A7). Retries twice
with backoff; keeps the last good refresh on failure. Emits EMF metrics for alarms.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Callable, Dict, List, Optional

from fare.timesem import UTC, now_utc, to_utc_iso
from fogcommon import corridor, log
from fogcommon.config import Config
from fogcommon.feeds import Feeds
from fogcommon.forecast import ForecastStore, content_hash, coverage_ok, refresh_id_for

BASE = "https://api.open-meteo.com/v1/forecast"
HOURLY = "temperature_2m,relative_humidity_2m,dew_point_2m,wind_speed_10m,cloud_cover_low,weather_code"


def build_url(points: List[dict]) -> str:
    q = {
        "latitude": ",".join(str(p["lat"]) for p in points),
        "longitude": ",".join(str(p["lon"]) for p in points),
        "hourly": HOURLY,
        "wind_speed_unit": "ms",
        "timezone": "GMT",
        "forecast_days": "3",
        "timeformat": "iso8601",
    }
    return BASE + "?" + urllib.parse.urlencode(q)


def _http(url: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "fog-mode/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def parse_response(payload, points: List[dict]) -> tuple[Dict[str, List[dict]], Optional[datetime]]:
    """Open-Meteo returns a list for multiple locations (a dict for one). Times are GMT
    without offset; we attach UTC explicitly (A5). Open-Meteo exposes no model run time
    in this response (E3 checks); issue time stays None and ages are 'since_fetched'."""
    blocks = payload if isinstance(payload, list) else [payload]
    if len(blocks) != len(points):
        raise ValueError(f"expected {len(points)} locations, got {len(blocks)}")
    out: Dict[str, List[dict]] = {}
    for p, b in zip(points, blocks):
        h = b.get("hourly") or {}
        times = h.get("time") or []
        rows = []
        for i, t in enumerate(times):
            vt = datetime.fromisoformat(t).replace(tzinfo=UTC)

            def g(k):
                arr = h.get(k) or []
                return arr[i] if i < len(arr) else None

            rows.append(
                {
                    "point_id": p["point_id"],
                    "valid_time": to_utc_iso(vt),
                    "temp_c": g("temperature_2m"),
                    "rh": g("relative_humidity_2m"),
                    "dewpoint_c": g("dew_point_2m"),
                    "wind_ms": g("wind_speed_10m"),
                    "cloud_low_pct": g("cloud_cover_low"),
                    "weather_code": g("weather_code"),
                    "model": "best_match",
                }
            )
        out[p["point_id"]] = rows
    return out, None


def run(now: Optional[datetime] = None, fetch: Callable[[str], object] = _http, sleep: Callable[[float], None] = time.sleep) -> dict:
    cfg = Config.load()
    now = now or now_utc()
    points = corridor.points()
    feeds = Feeds(cfg.table_ledger)
    url = build_url(points)
    payload, err = None, None
    for attempt in range(3):  # first try + two retries with backoff
        try:
            payload = fetch(url)
            break
        except Exception as e:  # noqa: BLE001
            err = e
            if attempt < 2:
                sleep(5 * (attempt + 1) ** 2)
    if payload is None:
        n = feeds.failure("forecast", now, f"fetch_failed: {type(err).__name__}")
        log.event("forecast_fetch_failed", consecutive=n)
        log.metric("ForecastIngestFailure", 1)
        return {"status": "failed", "consecutive_failures": n}

    rows_by_point, issue_time = parse_response(payload, points)
    rid = refresh_id_for(now)
    store = ForecastStore(cfg.table_forecast)
    n_rows = store.write_refresh(rid, rows_by_point, now, issue_time)
    complete = coverage_ok(rows_by_point, [p["point_id"] for p in points], now)
    all_rows = [r for rows in rows_by_point.values() for r in rows]
    chash = content_hash(all_rows)
    if complete:
        feeds.success(
            "forecast",
            now,
            last_complete_refresh_id=rid,
            last_complete_fetch_time=to_utc_iso(now),
            last_complete_issue_time=to_utc_iso(issue_time) if issue_time else None,
            content_hash=chash,
            points=len(points),
            status="ok",
        )
        log.metric("ForecastIngestSuccess", 1)
    else:
        n = feeds.failure("forecast", now, "partial_coverage")
        log.metric("ForecastIngestFailure", 1)
        log.event("forecast_partial", refresh_id=rid, consecutive=n)
    log.event("forecast_refresh", refresh_id=rid, rows=n_rows, complete=complete, content_hash=chash)
    return {"status": "ok" if complete else "partial", "refresh_id": rid, "rows": n_rows, "content_hash": chash}


def handler(event, context):
    return run()
