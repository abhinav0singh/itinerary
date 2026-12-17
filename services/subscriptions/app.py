"""Subscriptions Lambda (R5, A6).

POST   /v1/subscriptions              create topic fog-<sub_id>, subscribe the email (pending)
GET    /v1/subscriptions/{sub_id}     status (needs X-Subscription-Token)
DELETE /v1/subscriptions/{sub_id}     unsubscribe, delete the topic, close the record
"""

from __future__ import annotations

import re

from fare.timesem import now_utc, to_ist_iso
from fogcommon import log
from fogcommon import timetable as tt_mod
from fogcommon.config import Config
from fogcommon.http import ApiError, error, header, json_body, respond
from fogcommon.riskcore import validate_request
from fogcommon.subs import SubStore, status_view, token_for, token_ok
from fogcommon.timetable import JourneyError, resolve

EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,185}\.[A-Za-z]{2,24}$")
SUB_ID = re.compile(r"^sub_[a-z0-9]{12,40}$")


def create(event, cfg: Config):
    body = json_body(event)
    unknown = set(body) - {"journey", "email", "lang"}
    if unknown:
        raise ApiError(400, "bad_request", f"Unknown fields: {', '.join(sorted(unknown))}")
    email = str(body.get("email", "")).strip()
    if not EMAIL.match(email):
        raise ApiError(400, "bad_request", "A valid email address is required")
    if not isinstance(body.get("journey"), dict):
        raise ApiError(400, "bad_request", "journey is required")
    lang = body.get("lang", "en")
    if lang not in ("en", "hi"):
        raise ApiError(400, "bad_request", "lang must be 'en' or 'hi'")
    req = validate_request(body["journey"])
    now = now_utc()
    try:
        j = resolve(tt_mod.load(cfg.table_timetable), travel_date=req["date"], frm=req["from"], change=req["change"],
                    to=req["to"], leg1=req["leg1_train"], leg2=req["leg2_train"], now=now, leg2_date=req.get("leg2_date"))
    except JourneyError as e:
        raise ApiError(422, e.code, e.message, e.details or None)
    store = SubStore(cfg)
    item = store.create(req, j.journey_id, email, lang, j.connection_departure, j.leg2.arr, now)
    _track(cfg, j, item["sub_id"])
    return respond(201, {
        "sub_id": item["sub_id"],
        "journey_id": j.journey_id,
        "state": "pending",
        "unsubscribe_token": token_for(cfg, item["sub_id"]),
        "expires_at": to_ist_iso(item["expires_at"]),
        "message": "Check your inbox and click the AWS SNS confirmation link. No alert is sent before you confirm.",
    })


def _track(cfg: Config, j, sub_id: str) -> None:
    """Register both trains in tracked_trains so the poller knows what to poll."""
    from fogcommon import aws

    t = aws.table(cfg.table_tracked)
    for leg, at_change in ((j.leg1, j.leg1.arr), (j.leg2, j.leg2.dep)):
        t.update_item(
            Key={"train_date": f"{leg.train.number}#{leg.start_date.isoformat()}"},
            UpdateExpression="ADD subs :s SET at_change = if_not_exists(at_change, :c), #ttl = :ttl",
            ExpressionAttributeNames={"#ttl": "ttl"},
            ExpressionAttributeValues={":s": {sub_id}, ":c": at_change.isoformat(),
                                       ":ttl": int(j.leg2.arr.timestamp()) + 6 * 3600},
        )


def _authorised(event, cfg: Config) -> dict:
    sub_id = (event.get("pathParameters") or {}).get("sub_id", "")
    if not SUB_ID.match(sub_id):
        raise ApiError(404, "not_found", "Subscription not found")
    if not token_ok(cfg, sub_id, header(event, "X-Subscription-Token")):
        raise ApiError(403, "forbidden", "Missing or wrong token")
    item = SubStore(cfg).get(sub_id)
    if not item:
        raise ApiError(404, "not_found", "Subscription not found")
    return item


def get(event, cfg: Config):
    return respond(200, status_view(_authorised(event, cfg)))


def delete(event, cfg: Config):
    item = _authorised(event, cfg)
    store = SubStore(cfg)
    if item["state"] not in ("closed", "expired"):
        store.close(item, "unsubscribed", now_utc())
        log.metric("Unsubscribed", 1, Via="api")
    return respond(200, status_view(store.get(item["sub_id"])))


ROUTES = {
    ("POST", "/v1/subscriptions"): create,
    ("GET", "/v1/subscriptions/{sub_id}"): get,
    ("DELETE", "/v1/subscriptions/{sub_id}"): delete,
}


def handler(event, context):
    cfg = Config.load()
    fn = ROUTES.get((event.get("httpMethod"), event.get("resource")))
    try:
        if fn is None:
            raise ApiError(404, "not_found", "No such route")
        return fn(event, cfg)
    except ApiError as e:
        return error(e)
    except Exception as e:  # noqa: BLE001
        log.event("internal_error", error=type(e).__name__, detail=str(e)[:300])
        return error(ApiError(500, "internal", "Internal error"))
