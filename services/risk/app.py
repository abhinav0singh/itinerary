"""FARE API Lambda: risk, replay frames, corridor and health (API Gateway REST proxy).

POST /v1/journeys/risk        risk on the evidence ladder (reads caches only)
GET  /v1/replays              replay index (S3 replays/index.json)
GET  /v1/replays/{replay_id}  replay, truncated to frames <= t (S3 replays/<id>/<scenario>.json)
GET  /v1/corridor             stations and trains for the planner
GET  /v1/health               feed ages, quota, model version
"""

from __future__ import annotations

import json
import re

from fare.serving_api import ModelUnavailable
from fare.timesem import now_utc, parse, to_ist_iso
from fogcommon import aws, corridor, log
from fogcommon import engine as engine_mod
from fogcommon import timetable as tt_mod
from fogcommon.config import Config
from fogcommon.context import deps as load_deps
from fogcommon.feeds import Feeds
from fogcommon.forecast import serving
from fogcommon.http import ApiError, error, json_body, respond
from fogcommon.quota import QuotaGuard
from fogcommon.riskcore import compute, validate_request

REPLAY_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
SCENARIOS = ("base", "slow", "patchy", "degraded")


def _request_refresh(cfg: Config, trains) -> bool:
    """Ask the poller (async) to refresh same-day live readings. The poller applies the
    30-minute cache and the on-demand quota; this request never waits for RailRadar."""
    if not cfg.poller_function or not trains:
        return False
    try:
        aws.client("lambda").invoke(
            FunctionName=cfg.poller_function,
            InvocationType="Event",
            Payload=json.dumps({"ondemand": [{"train": t, "start_date": d} for t, d in trains]}).encode(),
        )
        return True
    except Exception as e:  # noqa: BLE001
        log.event("ondemand_invoke_failed", error=type(e).__name__)
        return False


def risk(event, cfg: Config):
    req = validate_request(json_body(event))
    now = now_utc()
    res = compute(req, now, load_deps(cfg, now))
    res.response["refresh_requested"] = _request_refresh(cfg, res.ondemand_trains)
    log.event("risk", journey_id=res.response["journey_id"], horizon=res.response["horizon"],
              level=res.response["evidence_level"], model=res.response["model_version"])
    log.metric("RiskRequests", 1, Level=res.response["evidence_level"])
    return respond(200, res.response)


def _s3_json(cfg: Config, key: str):
    try:
        obj = aws.client("s3").get_object(Bucket=cfg.bucket, Key=key)
    except aws.client("s3").exceptions.NoSuchKey:
        return None
    except Exception as e:  # noqa: BLE001
        if "NoSuchKey" in str(e) or "404" in str(e):
            return None
        raise
    return json.loads(obj["Body"].read())


def replay_index(event, cfg: Config):
    idx = _s3_json(cfg, "replays/index.json") or {"replays": []}
    return respond(200, idx, cache_s=300)


def replay(event, cfg: Config):
    rid = (event.get("pathParameters") or {}).get("replay_id", "")
    qs = event.get("queryStringParameters") or {}
    scenario = qs.get("scenario") or "base"
    if not REPLAY_ID.match(rid) or scenario not in SCENARIOS:
        raise ApiError(400, "bad_request", "Unknown replay id or scenario")
    doc = _s3_json(cfg, f"replays/{rid}/{scenario}.json")
    if doc is None:
        raise ApiError(404, "not_found", "Replay not found")
    t = qs.get("t")
    if t:
        from fare.replay_view import frames_until

        try:
            doc = frames_until(doc, t)
        except ValueError:
            raise ApiError(400, "bad_request", "t must be ISO 8601 with offset")
    return respond(200, doc, cache_s=3600)


def corridor_view(event, cfg: Config):
    """Only corridor stations (corridor.json) and trains stopping at two or more of them;
    stop times are limited to those stations so the payload stays small."""
    tt = tt_mod.load(cfg.table_timetable)
    c = corridor.load()
    names_hi = c.get("station_names_hi", {})
    pts = {p["point_id"]: p for p in c["points"]}
    keep = set(c["station_point"])
    stations = []
    for code in sorted(keep & set(tt.stations)):
        p = pts.get(c["station_point"].get(code, ""), {})
        stations.append({"code": code, "name": tt.stations[code], "name_hi": names_hi.get(code), "lat": p.get("lat"), "lon": p.get("lon")})
    trains = []
    for t in sorted(tt.trains.values(), key=lambda x: x.number):
        cs = [s for s in t.stops if s.station in keep]
        if len(cs) < 2:
            continue
        trains.append({
            "number": t.number, "name": t.name, "verified": t.verified, "origin": t.origin,
            "running_days": list(t.running_days), "stops": [s.station for s in cs],
            "times": [{"station": s.station, "seq": s.seq, "arr": s.sched_arr, "dep": s.sched_dep,
                       "day_offset": s.arr_day if s.sched_arr else s.dep_day} for s in cs],
        })
    change = [s for s in c.get("change_stations", []) if s in tt.stations]
    return respond(200, {"timetable_version": tt.version, "stations": stations, "change_stations": change, "trains": trains}, cache_s=600)


def health(event, cfg: Config):
    now = now_utc()
    feeds = Feeds(cfg.table_ledger)
    model_loaded, model_version, cap = False, cfg.model_version, None
    try:
        m, _ = engine_mod.load(cfg.bucket, cfg.model_version)
        model_loaded, cap = True, m.get("evidence_cap")
    except ModelUnavailable:
        pass

    rr = feeds.get("railradar")
    last = rr.get("last_success_at")
    rr_age = None if not last else round((now - parse(last)).total_seconds() / 60, 1)
    if not rr:
        rr_status = "not_configured"
    elif int(rr.get("consecutive_failures", 0)) >= 3:
        rr_status = "unavailable"
    elif rr_age is None or rr_age > 180:
        rr_status = "stale"
    else:
        rr_status = "ok"
    try:
        quota = QuotaGuard(cfg.table_ledger, cfg.railradar_monthly_limit, cfg.railradar_plan, cfg.railradar_daily_limit).usage(now)
    except Exception:  # noqa: BLE001
        quota = {"date": to_ist_iso(now)[:10], "used_scheduled": 0, "limit_scheduled": 0, "used_ondemand": 0, "limit_ondemand": 0}

    fc = feeds.get("forecast")
    sf = serving(fc, now)
    fc_status = "unavailable" if not fc else ("stale" if sf.freshness == "stale" else ("partial" if fc.get("last_failure_reason") == "partial_coverage" and int(fc.get("consecutive_failures", 0)) > 0 else "ok"))
    ttm = feeds.get("timetable")
    status = "ok"
    if not model_loaded:
        status = "down"
    elif rr_status in ("unavailable", "stale") or fc_status in ("stale", "unavailable"):
        status = "degraded"
    body = {
        "status": status,
        "now": to_ist_iso(now),
        "model_version": model_version,
        "model_loaded": model_loaded,
        "deploy_commit": cfg.deploy_commit,
        "feeds": {
            "railradar": {"status": rr_status, "last_success_at": to_ist_iso(last) if last else None, "age_min": rr_age,
                          "consecutive_failures": int(rr.get("consecutive_failures", 0)), "quota": quota,
                          "last_failure_at": to_ist_iso(rr["last_failure_at"]) if rr.get("last_failure_at") else None,
                          "last_failure_reason": rr.get("last_failure_reason")},
            "forecast": {"status": fc_status,
                         "last_complete_refresh_at": to_ist_iso(sf.fetch_time) if sf.fetch_time else None,
                         **sf.age.to_dict(), "freshness": sf.freshness, "points": int(fc.get("points", 0)) if fc else 0,
                         "content_hash": fc.get("content_hash") if fc else None},
            "timetable": {"version": ttm.get("version"), "loaded_at": to_ist_iso(ttm["loaded_at"]) if ttm.get("loaded_at") else None},
        },
    }
    if cap:
        body["evidence_cap"] = cap
    return respond(200, body)


ROUTES = {
    ("POST", "/v1/journeys/risk"): risk,
    ("GET", "/v1/replays"): replay_index,
    ("GET", "/v1/replays/{replay_id}"): replay,
    ("GET", "/v1/corridor"): corridor_view,
    ("GET", "/v1/health"): health,
}


def dispatch(event, routes):
    cfg = Config.load()
    fn = routes.get((event.get("httpMethod"), event.get("resource")))
    try:
        if fn is None:
            raise ApiError(404, "not_found", "No such route")
        return fn(event, cfg)
    except ApiError as e:
        return error(e)
    except ModelUnavailable as e:
        log.event("model_unavailable", detail=str(e))
        log.metric("ModelUnavailable", 1)
        return error(ApiError(503, "model_unavailable", "The prediction model is unavailable; no risk can be shown right now."))
    except Exception as e:  # noqa: BLE001
        log.event("internal_error", error=type(e).__name__, detail=str(e)[:300])
        return error(ApiError(500, "internal", "Internal error"))


def handler(event, context):
    return dispatch(event, ROUTES)
