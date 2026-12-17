"""Journey risk computation shared by the risk API and the poller's alert evaluation.

Reads only stored data (timetable, live_status, forecast_cache, model files): no
passenger request calls an external service. Returns the API response plus the alert
observation the state machine needs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from fare import ladder
from fare.alerts import Observation
from fare.evidence import EvidenceBasis
from fare.serving_api import Engine, LegQuery, LiveInput, Prediction, Query
from fare.timesem import IST, live_age, parse, to_ist_iso, to_utc_iso
from fogcommon import corridor
from fogcommon.engine import Manifest
from fogcommon.forecast import ForecastStore, ServingForecast, content_hash, night_features, night_window
from fogcommon.http import ApiError
from fogcommon.livestore import LiveStore
from fogcommon.timetable import JourneyError, ResolvedJourney, ResolvedLeg, Timetable, alternatives, resolve

MCT_MIN = 30
STATION_RE = re.compile(r"^[A-Z]{1,5}$")
TRAIN_RE = re.compile(r"^[0-9]{5}$")
REQ_FIELDS = ("date", "from", "change", "to", "leg1_train", "leg2_train")
OPT_FIELDS = ("leg2_date", "lang")


@dataclass
class Deps:
    timetable: Timetable
    manifest: Manifest
    engine: Engine
    live: Optional[LiveStore]
    forecast_store: Optional[ForecastStore]
    forecast: Optional[ServingForecast]


@dataclass
class RiskResult:
    response: dict
    journey: ResolvedJourney
    observation: Observation
    delta_min: float
    ondemand_trains: List[Tuple[str, str]] = field(default_factory=list)  # (train, start_date) worth refreshing


# ----------------------------------------------------------------------------- input


def validate_request(body: dict) -> dict:
    unknown = set(body) - set(REQ_FIELDS) - set(OPT_FIELDS)
    if unknown:
        raise ApiError(400, "bad_request", f"Unknown fields: {', '.join(sorted(unknown))}")
    missing = [k for k in REQ_FIELDS if not body.get(k)]
    if missing:
        raise ApiError(400, "bad_request", f"Missing fields: {', '.join(missing)}")
    out = {}
    for k in ("from", "change", "to"):
        v = str(body[k]).strip().upper()
        if not STATION_RE.match(v):
            raise ApiError(400, "invalid_station", f"Bad station code in '{k}'")
        out[k] = v
    for k in ("leg1_train", "leg2_train"):
        v = str(body[k]).strip()
        if not TRAIN_RE.match(v):
            raise ApiError(400, "invalid_train", f"'{k}' must be a 5-digit train number")
        out[k] = v
    for k in ("date", "leg2_date"):
        if body.get(k):
            try:
                out[k] = date.fromisoformat(str(body[k]))
            except ValueError:
                raise ApiError(400, "invalid_date", f"'{k}' must be YYYY-MM-DD")
    lang = body.get("lang", "en")
    if lang not in ("en", "hi"):
        raise ApiError(400, "bad_request", "lang must be 'en' or 'hi'")
    out["lang"] = lang
    return out


# ----------------------------------------------------------------------------- live


def _live_for_leg(deps: Deps, leg: ResolvedLeg, now: datetime, delta_min: float, horizon: str):
    """Returns (LiveInput|None, live-dict for response, run_status, report_time used or None)."""
    empty = {"delay_min": None, "last_station": None, "reported_at": None, "received_at": None,
             "age_min": None, "age_basis": "unknown", "fresh": False, "deadline_min": ladder.live_deadline_min(delta_min)}
    if deps.live is None:
        return None, empty, "unknown", None
    it = deps.live.latest(leg.train.number, leg.start_date.isoformat())
    if not it:
        return None, empty, ("scheduled" if horizon != "H0" else "unknown"), None
    provider = it.get("provider_report_time") if it.get("report_time_basis") == "provider" else None
    age = live_age(now, provider, it.get("received_at_actual") or it.get("received_at"))
    fresh = ladder.live_is_fresh(age.minutes, delta_min)
    status = str(it.get("status", "unknown"))
    run_status = {"running": "running", "cancelled": "cancelled", "diverted": "diverted", "not_started": "scheduled", "completed": "running"}.get(status, "unknown")
    d = {
        "delay_min": int(it["delay_min"]) if it.get("delay_min") is not None else None,
        "last_station": it.get("last_station"),
        "reported_at": to_ist_iso(it["provider_report_time"]) if provider else None,
        "received_at": to_ist_iso(it.get("received_at_actual") or it["received_at"]),
        **age.to_dict(),
        "fresh": fresh,
        "deadline_min": ladder.live_deadline_min(delta_min),
    }
    li = None
    if fresh and d["delay_min"] is not None and horizon == "H0":
        li = LiveInput(delay_min=d["delay_min"], age_min=age.minutes, fresh=True, station=d["last_station"],
                       hrs_to_change=_hrs_to_change(leg, d["last_station"]))
    # the identity of this reading for A3 (provider time, or first-receipt stand-in)
    rpt = it.get("provider_report_time")
    return li, d, run_status, (rpt if li is not None else None)


def _hrs_to_change(leg: ResolvedLeg, station: Optional[str]) -> Optional[float]:
    """Scheduled hours from the reported station to the leg's change-station event."""
    if not station:
        return None
    st = leg.train.stop(station)
    if st is None or st.seq > leg.alight.seq:
        return None
    t = st.at(leg.start_date, "dep") or st.at(leg.start_date, "arr")
    if t is None:
        return None
    return max(0.0, (leg.arr - t).total_seconds() / 3600.0)


# ----------------------------------------------------------------------------- fog


def _fog(deps: Deps, j: ResolvedJourney, horizon: str, now: datetime):
    """Returns (fog_score_by_leg, fog_risk dict|None, forecast basis (hash, issue), warnings)."""
    warns: List[str] = []
    m = deps.manifest
    if not m.fog_enabled:
        return [None, None], None, (None, None), warns
    sf = deps.forecast
    if sf is None or sf.freshness == "stale" or deps.forecast_store is None:
        return [None, None], None, (None, None), ["weather_unavailable"]
    if horizon == "H3":
        return [None, None], None, (None, None), ["weather_unavailable"]
    lead_days = {"H0": {0}, "H1": {1, 2}}[horizon]
    used_rows: List[dict] = []
    scores: List[Optional[float]] = []
    best = (None, None)  # (score, driver)
    for leg in (j.leg1, j.leg2):
        pts = []
        for s in leg.train.stops:
            if leg.board.seq <= s.seq <= leg.alight.seq:
                p = corridor.point_for(s.station)
                if p and p not in pts:
                    pts.append(p)
        nights = sorted({(leg.dep - timedelta(hours=10)).astimezone(IST).date(), (leg.arr - timedelta(hours=10)).astimezone(IST).date()})
        leg_best = None
        for p in pts:
            for nd in nights:
                ws, we = night_window(datetime(nd.year, nd.month, nd.day, 12, tzinfo=IST))
                if we < leg.dep - timedelta(hours=2) or ws > leg.arr:
                    continue
                rows = deps.forecast_store.rows(p, sf.refresh_id, ws, we)
                ok = [r for r in rows if int(r.get("lead_hours", -1)) // 24 in lead_days]
                if len(ok) < len(rows) or not rows:
                    continue  # no lead match counts as missing (A7)
                feats = night_features(ok)
                sc = m.fog_score(feats)
                if sc is None:
                    continue
                for r in ok:
                    used_rows.append({**r, "point_id": p})
                if leg_best is None or sc > leg_best:
                    leg_best = sc
                if best[0] is None or sc > best[0]:
                    best = (sc, f"{corridor.point_name(p)}, night of {nd.day} {nd.strftime('%b')}")
        scores.append(leg_best)
    if best[0] is None:
        return [None, None], None, (None, None), ["weather_unavailable"]
    if sf.freshness == "aging":
        warns.append("forecast_aging")
    fog = {
        "band": m.fog_band(best[0]),
        "kind": "proxy",
        "forecast_fetched_at": to_ist_iso(sf.fetch_time) if sf.fetch_time else None,
        "forecast_issued_at": to_ist_iso(sf.issue_time) if sf.issue_time else None,
        **sf.age.to_dict(),
        "freshness": sf.freshness,
        "driver": best[1],
    }
    return scores, fog, (content_hash(used_rows), sf.issue_time), warns


# ----------------------------------------------------------------------------- core


def _query(j: ResolvedJourney, leg2: ResolvedLeg, now: datetime, horizon: str, lives, fog_scores) -> Query:
    slack = int((leg2.dep - j.leg1.arr).total_seconds() // 60)
    return Query(
        t=now,
        horizon=horizon,
        legs=[
            LegQuery(1, j.leg1.train.number, j.leg1.start_date, j.leg1.train.category, j.change, "arrival",
                     j.leg1.arr, False, j.leg1.alight.distance_km, lives[0]),
            LegQuery(2, leg2.train.number, leg2.start_date, leg2.train.category, j.change, "departure",
                     leg2.dep, leg2.train.origin == j.change, leg2.board.distance_km, lives[1]),
        ],
        slack_min=slack,
        mct_min=MCT_MIN,
        pair_id=f"{j.leg1.train.number}-{leg2.train.number}-{j.change}",
        fog_score=max([s for s in fog_scores if s is not None], default=None),
        fog_score_by_leg=list(fog_scores),
    )


def _r(v):
    return None if v is None else round(float(v), 1)


def compute(req: dict, now: datetime, deps: Deps, with_alternatives: bool = True) -> RiskResult:
    try:
        j = resolve(
            deps.timetable, travel_date=req["date"], frm=req["from"], change=req["change"], to=req["to"],
            leg1=req["leg1_train"], leg2=req["leg2_train"], now=now, leg2_date=req.get("leg2_date"),
        )
    except JourneyError as e:
        raise ApiError(422, e.code, e.message, e.details or None)

    m = deps.manifest
    hz = ladder.horizon(now, j.connection_departure)
    delta_min = (j.connection_departure - now).total_seconds() / 60.0  # Δ to the connection
    warnings: List[str] = ["cancellation_not_modelled"]

    li1, live1, rs1, rpt1 = _live_for_leg(deps, j.leg1, now, delta_min, hz)
    li2, live2, rs2, rpt2 = _live_for_leg(deps, j.leg2, now, delta_min, hz)
    ondemand: List[Tuple[str, str]] = []
    if hz == "H0" and delta_min <= 12 * 60:
        for leg, li, lv in ((j.leg1, li1, live1), (j.leg2, li2, live2)):
            if lv["age_min"] is None or lv["age_min"] > 30:
                ondemand.append((leg.train.number, leg.start_date.isoformat()))
        if li1 is None:
            warnings.append("live_data_stale" if live1["delay_min"] is not None else "live_data_unavailable")
        if rs1 == "unknown" or rs2 == "unknown":
            warnings.append("cancellation_status_unknown")
    cancelled = rs1 in ("cancelled", "diverted") or rs2 in ("cancelled", "diverted")

    fog_scores, fog, (fc_hash, fc_issue), fog_warn = _fog(deps, j, hz, now)
    warnings += fog_warn

    pred: Prediction = deps.engine.predict(_query(j, j.leg2, now, hz, (li1, li2), fog_scores))
    label = j.label_quality if pred.pair_known else "insufficient"
    if j.label_quality == "approximate":
        warnings.append("departure_assumed_equal_arrival_delay")
    if m.get("engine") == "baseline":
        warnings.append("baseline_engine")
    verified = j.leg1.train.verified and j.leg2.train.verified
    lr = ladder.resolve(ladder.LadderInput(cap=m.cap_for(pred.variant, hz), label_quality=label,
                                           timetable_verified=verified, cancelled=cancelled, p=pred.p_miss))
    warnings += lr.warnings

    show_ranges = lr.level != "facts"
    legs_out = []
    for rl, lp, lv, rs, ev in ((j.leg1, pred.legs[0], live1, rs1, "arrival"), (j.leg2, pred.legs[1], live2, rs2, "departure")):
        legs_out.append({
            "leg": rl.leg,
            "train": rl.train.number,
            "train_name": rl.train.name,
            "start_date": rl.start_date.isoformat(),
            "from": rl.board.station,
            "to": rl.alight.station,
            "at": j.change,
            "event": ev,
            "scheduled": to_ist_iso(rl.arr if ev == "arrival" else rl.dep),
            "delay_p10": _r(lp.p10) if show_ranges else None,
            "delay_p50": _r(lp.p50) if show_ranges else None,
            "delay_p90": _r(lp.p90) if show_ranges else None,
            "label_quality": label if rl.leg == 2 else ("exact" if label != "insufficient" else "insufficient"),
            "run_status": rs,
            "live": lv,
            "timetable": {"version": rl.train.timetable_version, "verified": rl.train.verified,
                          "latest_observed_run": rl.train.latest_observed_run},
        })

    alts = []
    if with_alternatives:
        for alt in alternatives(deps.timetable, j, req["to"]):
            ap = deps.engine.predict(_query(j, alt, now, hz, (li1, None), fog_scores))
            alt_label = ("exact" if alt.train.origin == j.change else "approximate") if ap.pair_known else "insufficient"
            alr = ladder.resolve(ladder.LadderInput(cap=m.cap_for(ap.variant, hz), label_quality=alt_label,
                                                    timetable_verified=alt.train.verified and j.leg1.train.verified,
                                                    p=ap.p_miss))
            alts.append(({"low": 0, "medium": 1, "high": 2}.get(alr.risk_band, 3), alt.arr, {
                "leg2_train": alt.train.number,
                "train_name": alt.train.name,
                "depart": to_ist_iso(alt.dep),
                "arrive": to_ist_iso(alt.arr),
                "slack_min": int((alt.dep - j.leg1.arr).total_seconds() // 60),
                "risk_band": alr.risk_band,
                "miss_probability": alr.miss_probability,
                "seat_availability_checked": False,
            }))
        alts.sort(key=lambda x: (x[0], x[1]))

    seen = set()
    warnings = [w for w in warnings if not (w in seen or seen.add(w))]
    response = {
        "journey_id": j.journey_id,
        "predicted_at": to_ist_iso(now),
        "horizon": hz,
        "evidence_level": lr.level,
        "evidence_reason": lr.reason,
        "miss_probability": lr.miss_probability,
        "risk_band": lr.risk_band,
        "scheduled_slack_min": j.slack_min,
        "min_connection_min": MCT_MIN,
        "legs": legs_out,
        "fog_risk": fog,
        "alternatives": [a[2] for a in alts[:5]],
        "warnings": warnings,
        "model_version": m.version,
        "timetable_version": j.timetable_version,
        "refresh_requested": False,
    }

    used_live = li1 is not None or li2 is not None
    kind = ladder.observation_kind(delta_min, used_live)
    if kind == "live":
        fresh = True  # only fresh readings are used as live inputs
    elif kind == "forecast":
        fresh = pred.used_forecast and fc_hash is not None and (deps.forecast is not None and deps.forecast.freshness != "stale")
    else:
        fresh = False
    obs = Observation(
        t=now,
        p=lr.miss_probability,
        band=lr.risk_band,
        evidence_level=lr.level,
        kind=kind,
        # A3: only inputs the prediction used count as evidence; display-only fog does not
        basis=EvidenceBasis((rpt1, rpt2), fc_hash if pred.used_forecast else None, fc_issue if pred.used_forecast else None),
        fresh=fresh,
        model_version=m.version,
    )
    return RiskResult(response=response, journey=j, observation=obs, delta_min=delta_min, ondemand_trains=ondemand)
