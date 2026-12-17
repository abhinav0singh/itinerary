"""RailRadar live-status client (https://railradar.in/docs/live-train-status).

GET {base}/v1/trains/{number}/live?date=YYYY-MM-DD with ``X-Api-Key``.
We keep only what FARE needs: current delay, last station, the provider's own
``lastUpdatedAt`` (A5 provider_report_time; experiment E2 confirms its meaning), run
status, exceptions (cancellations/diversions) and the actual times at corridor halts.

Terms: RailRadar data is display-only; we never redistribute raw responses.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from fare.timesem import to_utc_iso


class RailRadarError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(f"{status} {code} {message}")
        self.status = status
        self.code = code

    @property
    def retryable(self) -> bool:
        return self.status in (0, 429, 500, 502, 503, 504)


@dataclass
class LiveReading:
    train: str
    start_date: str
    delay_min: Optional[int]
    last_station: Optional[str]
    last_seq: Optional[int]
    provider_report_time: Optional[str]  # UTC ISO, from data.lastUpdatedAt
    status: str  # running | not_started | completed | cancelled | diverted | unknown
    is_live: bool
    exceptions: List[dict] = field(default_factory=list)
    stations: Dict[str, dict] = field(default_factory=dict)  # code -> {delay_arr, delay_dep, act_arr, act_dep}

    def content_hash(self) -> str:
        body = {
            "d": self.delay_min,
            "s": self.last_station,
            "q": self.last_seq,
            "st": self.status,
            "x": self.exceptions,
            "stations": self.stations,
        }
        return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _run_status(data: dict) -> str:
    exc = data.get("exceptions") or []
    for e in exc:
        t = str(e.get("type", "")).lower()
        if "cancel" in t and "partial" not in t:
            return "cancelled"
        if "divert" in t:
            return "diverted"
    s = str(data.get("status", "unknown")).lower().replace("_", "-")
    return {"running": "running", "not-started": "not_started", "completed": "completed", "arrived": "completed"}.get(s, s or "unknown")


def parse_live(payload: dict, train: str, start_date: str, keep_stations: Optional[set] = None) -> LiveReading:
    if not payload.get("success", False):
        err = payload.get("error") or {}
        raise RailRadarError(200, str(err.get("code", "UNSUCCESSFUL")), str(err.get("message", "")))
    d = payload.get("data") or {}
    cur = d.get("currentLocation") or {}
    stations: Dict[str, dict] = {}
    for stop in d.get("route") or []:
        code = stop.get("stationCode")
        if not code or (keep_stations is not None and code not in keep_stations):
            continue
        stations[code] = {
            "seq": stop.get("sequence"),
            "act_arr": to_utc_iso(stop["actualArrival"]) if stop.get("actualArrival") else None,
            "act_dep": to_utc_iso(stop["actualDeparture"]) if stop.get("actualDeparture") else None,
            "delay_arr": stop.get("delayArrival"),
            "delay_dep": stop.get("delayDeparture"),
            "status": stop.get("status"),
        }
    rep = d.get("lastUpdatedAt")
    delay = d.get("delayMinutes", cur.get("delayMinutes"))
    return LiveReading(
        train=train,
        start_date=start_date,  # key by the run we asked for, not the provider echo
        delay_min=int(delay) if delay is not None else None,
        last_station=cur.get("stationCode") or (d.get("previousHalt") or {}).get("stationCode"),
        last_seq=cur.get("sequence"),
        provider_report_time=to_utc_iso(rep) if rep else None,
        status=_run_status(d),
        is_live=bool(d.get("isLive", False)),
        exceptions=[{"type": e.get("type"), "station": e.get("stationCode")} for e in d.get("exceptions") or []],
        stations=stations,
    )


Fetcher = Callable[[str, dict, float], dict]


def _http_get(url: str, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        code = "HTTP_ERROR"
        try:
            code = json.loads(e.read().decode()).get("error", {}).get("code", code)
        except Exception:
            pass
        raise RailRadarError(e.code, code)
    except (urllib.error.URLError, TimeoutError) as e:
        raise RailRadarError(0, "NETWORK", str(e))


class RailRadarClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.railradar.in",
        timeout: float = 8.0,
        retry_delay_s: float = 60.0,
        fetcher: Fetcher = _http_get,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not api_key:
            raise ValueError("RailRadar API key missing")
        self._key = api_key
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.retry_delay_s = retry_delay_s
        self._fetch = fetcher
        self._sleep = sleep

    def live(self, train: str, start_date: str, keep_stations: Optional[set] = None, retry: bool = True) -> LiveReading:
        """One logical lookup. V4: on failure retry once after 60 s. The caller must have
        acquired quota for *each* HTTP attempt, so it passes ``retry=False`` when it
        cannot afford a second call."""
        q = urllib.parse.urlencode({"date": start_date, "haltsOnly": "true"})
        url = f"{self.base}/v1/trains/{urllib.parse.quote(train)}/live?{q}"
        headers = {"X-Api-Key": self._key, "Accept": "application/json", "User-Agent": "fog-mode/1.0"}
        try:
            return parse_live(self._fetch(url, headers, self.timeout), train, start_date, keep_stations)
        except RailRadarError as e:
            if not (retry and e.retryable):
                raise
            self._sleep(self.retry_delay_s)
            return parse_live(self._fetch(url, headers, self.timeout), train, start_date, keep_stations)
