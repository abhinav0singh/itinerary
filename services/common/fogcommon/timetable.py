"""Timetable access and A7 journey validation.

DynamoDB table ``timetable``: pk ``train`` (S), sk ``seq`` (N).
  seq 0     train meta: name, origin, verified, running_days, last_seen_running,
            latest_observed_run, runs_28d, timetable_version, category
  seq >= 1  stops: station_code, station_name, sched_arr "HH:MM"|None,
            sched_dep "HH:MM"|None, arr_day_offset, dep_day_offset, distance_km
Loaded from the data pipeline's timetable.json by tools/load_timetable.py.

The whole corridor timetable is small, so the risk Lambda keeps it in memory (refreshed
every 10 minutes) instead of querying per request.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from fare.timesem import IST

from fogcommon import aws

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_DAYS_AHEAD = 7


@dataclass(frozen=True)
class Stop:
    seq: int
    station: str
    name: str
    sched_arr: Optional[str]
    sched_dep: Optional[str]
    arr_day: int
    dep_day: int
    distance_km: Optional[float] = None

    def at(self, start_date: date, which: str) -> Optional[datetime]:
        hhmm = self.sched_arr if which == "arr" else self.sched_dep
        if not hhmm:
            return None
        h, m = (int(x) for x in hhmm.split(":"))
        off = self.arr_day if which == "arr" else self.dep_day
        d = start_date + timedelta(days=off)
        return datetime(d.year, d.month, d.day, h, m, tzinfo=IST)


@dataclass(frozen=True)
class Train:
    number: str
    name: str
    origin: str
    verified: bool
    running_days: Tuple[str, ...]
    latest_observed_run: Optional[str]
    timetable_version: str
    category: Optional[str]
    stops: Tuple[Stop, ...]

    def stop(self, station: str) -> Optional[Stop]:
        for s in self.stops:
            if s.station == station:
                return s
        return None

    def runs_on(self, start_date: date) -> bool:
        return WEEKDAYS[start_date.weekday()] in self.running_days


@dataclass
class Timetable:
    version: str
    trains: Dict[str, Train] = field(default_factory=dict)
    stations: Dict[str, str] = field(default_factory=dict)  # code -> name

    @classmethod
    def from_items(cls, items: List[dict]) -> "Timetable":
        meta: Dict[str, dict] = {}
        stops: Dict[str, List[Stop]] = {}
        for it in items:
            tr = str(it["train"])
            seq = int(it["seq"])
            if seq == 0:
                meta[tr] = it
            else:
                stops.setdefault(tr, []).append(
                    Stop(
                        seq=seq,
                        station=it["station_code"],
                        name=it.get("station_name", it["station_code"]),
                        sched_arr=it.get("sched_arr"),
                        sched_dep=it.get("sched_dep"),
                        arr_day=int(it.get("arr_day_offset", it.get("day_offset", 0))),
                        dep_day=int(it.get("dep_day_offset", it.get("day_offset", 0))),
                        distance_km=float(it["distance_km"]) if it.get("distance_km") is not None else None,
                    )
                )
        tt = cls(version="unknown")
        versions = set()
        for tr, m in meta.items():
            st = tuple(sorted(stops.get(tr, []), key=lambda s: s.seq))
            versions.add(m.get("timetable_version", "unknown"))
            tt.trains[tr] = Train(
                number=tr,
                name=m.get("name", tr),
                origin=m.get("origin") or (st[0].station if st else ""),
                verified=bool(m.get("verified", False)),
                running_days=tuple(m.get("running_days") or ()),
                latest_observed_run=m.get("latest_observed_run"),
                timetable_version=m.get("timetable_version", "unknown"),
                category=m.get("category"),
                stops=st,
            )
            for s in st:
                tt.stations.setdefault(s.station, s.name)
        tt.version = sorted(versions)[-1] if versions else "unknown"
        return tt


_CACHE: Dict[str, Tuple[float, Timetable]] = {}
CACHE_S = 600


def load(table_name: str, force: bool = False) -> Timetable:
    hit = _CACHE.get(table_name)
    if hit and not force and time.time() - hit[0] < CACHE_S:
        return hit[1]
    t = aws.table(table_name)
    items: List[dict] = []
    kw: dict = {}
    while True:
        r = t.scan(**kw)
        items.extend(r.get("Items", []))
        if "LastEvaluatedKey" not in r:
            break
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
    tt = Timetable.from_items(items)
    _CACHE[table_name] = (time.time(), tt)
    return tt


def clear_cache() -> None:
    _CACHE.clear()


# ----------------------------------------------------------------------------- journeys


class JourneyError(Exception):
    def __init__(self, code: str, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class ResolvedLeg:
    leg: int
    train: Train
    start_date: date
    board: Stop
    alight: Stop
    dep: datetime  # scheduled departure from board (IST)
    arr: datetime  # scheduled arrival at alight (IST)


@dataclass(frozen=True)
class ResolvedJourney:
    journey_id: str
    leg1: ResolvedLeg
    leg2: ResolvedLeg
    change: str
    slack_min: int
    label_quality: str  # exact | approximate (insufficient decided by the model manifest)
    timetable_version: str

    @property
    def pair_id(self) -> str:
        return f"{self.leg1.train.number}-{self.leg2.train.number}-{self.change}"

    @property
    def change_arrival(self) -> datetime:
        return self.leg1.arr

    @property
    def connection_departure(self) -> datetime:
        return self.leg2.dep


def journey_id_for(leg1: str, sd1: date, leg2: str, sd2: date, frm: str, chg: str, to: str) -> str:
    raw = f"{leg1}|{sd1.isoformat()}|{leg2}|{sd2.isoformat()}|{frm}|{chg}|{to}"
    return "j_" + hashlib.sha256(raw.encode()).hexdigest()[:12]


def _leg(tt: Timetable, n: int, number: str, board: str, alight: str) -> Tuple[Train, Stop, Stop]:
    tr = tt.trains.get(number)
    if tr is None:
        raise JourneyError("invalid_train", f"Train {number} is not in the corridor timetable", {"leg": n})
    b, a = tr.stop(board), tr.stop(alight)
    if b is None or a is None:
        missing = board if b is None else alight
        raise JourneyError("invalid_station", f"Train {number} does not stop at {missing}", {"leg": n, "station": missing})
    if not b.seq < a.seq:
        raise JourneyError("invalid_station", f"Train {number} reaches {alight} before {board}", {"leg": n})
    if not b.sched_dep:
        raise JourneyError("invalid_station", f"Train {number} has no scheduled departure at {board}", {"leg": n})
    if not a.sched_arr:
        raise JourneyError("invalid_station", f"Train {number} has no scheduled arrival at {alight}", {"leg": n})
    return tr, b, a


def resolve(
    tt: Timetable,
    *,
    travel_date: date,
    frm: str,
    change: str,
    to: str,
    leg1: str,
    leg2: str,
    now: datetime,
    leg2_date: Optional[date] = None,
    max_slack_min: int = 24 * 60,
) -> ResolvedJourney:
    today = now.astimezone(IST).date()
    if travel_date < today - timedelta(days=1) or travel_date > today + timedelta(days=MAX_DAYS_AHEAD):
        raise JourneyError("invalid_date", f"Date must be within {MAX_DAYS_AHEAD} days from today (IST)", {"today": today.isoformat()})
    if len({frm, change, to}) != 3:
        raise JourneyError("invalid_station", "From, change and destination must be three different stations")

    t1, b1, a1 = _leg(tt, 1, leg1, frm, change)
    t2, b2, a2 = _leg(tt, 2, leg2, change, to)

    sd1 = travel_date - timedelta(days=b1.dep_day)
    if not t1.runs_on(sd1):
        raise JourneyError("not_running", f"Train {leg1} does not run on that day", {"leg": 1, "running_days": list(t1.running_days)})
    dep1, arr1 = b1.at(sd1, "dep"), a1.at(sd1, "arr")

    if leg2_date is not None:
        sd2 = leg2_date - timedelta(days=b2.dep_day)
        if not t2.runs_on(sd2):
            raise JourneyError("not_running", f"Train {leg2} does not run on that day", {"leg": 2, "running_days": list(t2.running_days)})
    else:
        sd2 = None
        best = None
        for k in range(-3, 4):
            cand = arr1.date() - timedelta(days=b2.dep_day) + timedelta(days=k)
            if not t2.runs_on(cand):
                continue
            d = b2.at(cand, "dep")
            if d >= arr1 and (best is None or d < best):
                best, sd2 = d, cand
        if sd2 is None:
            raise JourneyError("no_connection", f"No run of {leg2} departs {change} after {leg1} arrives")
    dep2, arr2 = b2.at(sd2, "dep"), a2.at(sd2, "arr")
    slack = int((dep2 - arr1).total_seconds() // 60)
    if slack < 0 or slack > max_slack_min:
        raise JourneyError("no_connection", f"Scheduled connection time is {slack} min", {"slack_min": slack})
    if dep2 < now:
        raise JourneyError("invalid_date", "This connection has already departed")

    label = "exact" if t2.origin == change else "approximate"
    return ResolvedJourney(
        journey_id=journey_id_for(leg1, sd1, leg2, sd2, frm, change, to),
        leg1=ResolvedLeg(1, t1, sd1, b1, a1, dep1, arr1),
        leg2=ResolvedLeg(2, t2, sd2, b2, a2, dep2, arr2),
        change=change,
        slack_min=slack,
        label_quality=label,
        timetable_version=t1.timetable_version if t1.timetable_version == t2.timetable_version else tt.version,
    )


def alternatives(
    tt: Timetable, j: ResolvedJourney, to: str, min_slack: int = 30, max_slack: int = 12 * 60
) -> List[ResolvedLeg]:
    """Other leg-2 trains from the same change station to ``to`` after leg 1 arrives (R4)."""
    out: List[ResolvedLeg] = []
    for tr in tt.trains.values():
        if tr.number == j.leg2.train.number:
            continue
        b, a = tr.stop(j.change), tr.stop(to)
        if not b or not a or b.seq >= a.seq or not b.sched_dep or not a.sched_arr:
            continue
        for k in range(-2, 3):
            sd = j.change_arrival.date() - timedelta(days=b.dep_day) + timedelta(days=k)
            if not tr.runs_on(sd):
                continue
            dep = b.at(sd, "dep")
            slack = (dep - j.change_arrival).total_seconds() / 60
            if min_slack <= slack <= max_slack:
                out.append(ResolvedLeg(2, tr, sd, b, a, dep, a.at(sd, "arr")))
    return out
