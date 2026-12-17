"""SYNTHETIC fixtures for tests and the frontend's sample replay files.

Nothing here is real data: train numbers start with 9 and every replay built
from these fixtures carries ``"synthetic": true``. Real replays are built from the
Phase-1 stop_events table and the frozen population.
"""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from typing import Sequence

from .forecast_source import FunctionForecastSource
from .model_api import Journey, Leg, StopEvent
from .timeutil import IST

# (station, sched arr offset min, sched dep offset min) from the origin departure
LEG1_ROUTE = (("NDLS", None, 0), ("GZB", 35, 37), ("ALJN", 165, 170), ("TDL", 215, 217),
              ("ETW", 270, 272), ("CNB", 330, 340), ("LKO", 420, None))
LEG2_ROUTE = (("CNB", None, 0), ("FTP", 100, 102), ("PRYJ", 165, 175), ("MZP", 235, 237), ("BSB", 330, None))
LEG1_TRAIN, LEG2_TRAIN = "90101", "90202"
LEG1_ORIGIN_TIME, LEG2_ORIGIN_TIME = time(22, 0), time(5, 0)   # IST; leg 1 starts the evening before
STATION_NAMES = {"NDLS": "New Delhi", "GZB": "Ghaziabad", "ALJN": "Aligarh Jn", "TDL": "Tundla Jn",
                 "ETW": "Etawah Jn", "CNB": "Kanpur Central", "LKO": "Lucknow", "FTP": "Fatehpur",
                 "PRYJ": "Prayagraj Jn", "MZP": "Mirzapur", "BSB": "Varanasi Jn"}


def make_run(train: str, start_date: date, origin_time: time, route, delays: Sequence[float],
             source: str = "synthetic") -> list[StopEvent]:
    """Actual = scheduled + that stop's delay (arrival and departure alike)."""
    t0 = datetime.combine(start_date, origin_time, tzinfo=IST)
    out = []
    for seq, ((st, a, d), dl) in enumerate(zip(route, delays), start=1):
        sa = t0 + timedelta(minutes=a) if a is not None else None
        sd = t0 + timedelta(minutes=d) if d is not None else None
        aa = sa + timedelta(minutes=dl) if sa else None
        ad = sd + timedelta(minutes=dl) if sd else None
        out.append(StopEvent(train, start_date, seq, st, sa, sd, aa, ad,
                             dl if sa else None, dl if sd else None, True, source, "MAIL_EXP"))
    return out


def synthetic_journey(service_date: date, leg1_delays: Sequence[float], leg2_delays: Sequence[float],
                      history_days: int = 14, history_seed: int = 7, history_leg1_mean: float = 45.0):
    """Returns (journey, leg1_stops, leg2_stops, history_rows)."""
    leg1_start = service_date - timedelta(days=1)
    leg1 = make_run(LEG1_TRAIN, leg1_start, LEG1_ORIGIN_TIME, LEG1_ROUTE, leg1_delays)
    leg2 = make_run(LEG2_TRAIN, service_date, LEG2_ORIGIN_TIME, LEG2_ROUTE, leg2_delays)
    rng = random.Random(history_seed)
    hist: list[StopEvent] = []
    for k in range(1, history_days + 1):
        base = max(0.0, rng.gauss(history_leg1_mean, 25))
        d1 = [base * f for f in (0.1, 0.3, 0.55, 0.7, 0.85, 1.0, 1.1)]
        hist += make_run(LEG1_TRAIN, leg1_start - timedelta(days=k), LEG1_ORIGIN_TIME, LEG1_ROUTE, d1)
        b2 = max(0.0, rng.gauss(8, 6))
        hist += make_run(LEG2_TRAIN, service_date - timedelta(days=k), LEG2_ORIGIN_TIME, LEG2_ROUTE,
                         [b2, b2 + 5, b2 + 10, b2 + 12, b2 + 15])
    s1 = next(s for s in leg1 if s.station_code == "CNB")
    s2 = next(s for s in leg2 if s.station_code == "CNB")
    j = Journey(pair_id=f"syn_{LEG1_TRAIN}_{LEG2_TRAIN}_CNB", service_date=service_date, change_station="CNB",
                leg1=Leg(LEG1_TRAIN, leg1_start, "NDLS", "CNB"), leg2=Leg(LEG2_TRAIN, service_date, "CNB", "BSB"),
                sched_arr_change=s1.sched_arr, sched_dep_change=s2.sched_dep, label_quality="exact")
    return j, leg1, leg2, hist


# Demo pair: a fog night with a missed connection, and one where it held (both synthetic).
MISSED_LEG1 = (10, 45, 95, 120, 140, 160, 175)
MISSED_LEG2 = (10, 12, 15, 18, 20)
HELD_LEG1 = (5, 15, 30, 40, 45, 50, 60)
HELD_LEG2 = (5, 8, 10, 12, 15)


def synthetic_forecast(fog_by_date: dict[date, float] | None = None, default: float = 0.6) -> FunctionForecastSource:
    """Fog-risk values that change once per UTC day, so a 3-hourly re-fetch with the same
    values has the same content hash (A3: not new evidence)."""
    fog_by_date = fog_by_date or {}

    def fn(fetch: datetime):
        x = fog_by_date.get(fetch.date(), default)
        return {pt: {"night": {"fog_risk": x}} for pt in ("DEL", "LKO", "PRY", "VNS")}

    return FunctionForecastSource(fn)
