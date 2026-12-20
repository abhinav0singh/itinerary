"""Poller Lambda (EventBridge every 15 min; also invoked async for on-demand refresh).

Each tick, in order:
  1. reconcile subscriptions (A6): pending -> watching on a real subscription ARN; a topic
     whose subscription vanished (SNS's own unsubscribe link) -> closed; pending for 48 h
     -> expired (topic deleted); connection time passed -> closed (journey_ended);
  2. poll RailRadar for due tracked trains under fare.polling.plan_tick, every call behind
     the atomic quota guard (A4) and written idempotently per 15-min slot;
  3. evaluate every live subscription through fare.alerts.step on stored data only, and
     publish alert / all-clear emails record-then-publish (A6).

Event shapes:
  EventBridge scheduled event                     -> full tick
  {"ondemand": [{"train": "12302", "start_date": "2026-12-18"}]}   -> on-demand lookups (30-min cache, 20 % quota)
  {"replay_drive": {"sub_id": "...", "replay_id": "...", "scenario": "base"}}  -> A8 demo: drive a confirmed
      subscription's real state machine + SNS from a development-window replay
  {"maintenance": true}                           -> hourly cleanup (expired subscriptions)
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fare import alerts as A
from fare import ladder, polling
from fare.evidence import EvidenceBasis
from fare.serving_api import ModelUnavailable
from fare.timesem import IST, now_utc, parse, to_utc_iso
from fogcommon import aws, corridor, log, secrets
from fogcommon.config import Config
from fogcommon.context import deps as load_deps
from fogcommon.feeds import Feeds
from fogcommon.http import ApiError
from fogcommon.livestore import LiveStore
from fogcommon.quota import ONDEMAND, SCHEDULED, QuotaGuard
from fogcommon.railradar import RailRadarClient, RailRadarError
from fogcommon.riskcore import compute, validate_request
from fogcommon.subs import PENDING_ARN, PENDING_EXPIRY_H, StaleVersion, SubStore

TICK_MIN = 15


def _slot(now: datetime) -> str:
    m = (now.minute // TICK_MIN) * TICK_MIN
    return to_utc_iso(now.replace(minute=m, second=0, microsecond=0))


def _keep_stations() -> set:
    return set(corridor.load()["station_point"].keys())


def _client(cfg: Config) -> Optional[RailRadarClient]:
    key = secrets.get(cfg.railradar_param)
    if not key:
        return None
    return RailRadarClient(key, cfg.railradar_base_url, retry_delay_s=float(os.environ.get("RETRY_DELAY_S", "60")))


def _quota(cfg: Config) -> QuotaGuard:
    return QuotaGuard(cfg.table_ledger, cfg.railradar_monthly_limit, cfg.railradar_plan, cfg.railradar_daily_limit)


def _fetch_guarded(cfg, client, quota, feeds, live, train, start_date, bucket, now, sk=None, remaining_ms=None) -> Optional[dict]:
    """One lookup, each HTTP attempt behind the quota guard. Retry once after 60 s only if
    quota and Lambda time allow (V4 failure rule); otherwise the next tick retries."""
    for attempt in (1, 2):
        if not quota.try_acquire(bucket, now):
            log.event("quota_denied", bucket=bucket, train=train)
            log.metric("QuotaDenied", 1, Bucket=bucket)
            return None
        try:
            reading = client.live(train, start_date, _keep_stations(), retry=False)
            item = live.put(reading, now_utc(), sk=sk, source=bucket)
            feeds.success("railradar", now_utc())
            log.metric("RailRadarCalls", 1, Bucket=bucket)
            log.metric("RailRadarSuccess", 1)
            return item
        except RailRadarError as e:
            log.metric("RailRadarCalls", 1, Bucket=bucket)
            if e.status in (404, 422, 400):  # not retryable: unknown train / not running that date
                # RailRadar answered; the feed works. Don't mark it unavailable for everyone.
                feeds.note("railradar", now_utc(), f"{e.status} {e.code} train {train} {start_date}")
                log.event("railradar_rejected", train=train, start_date=start_date, status=e.status, code=e.code)
                return None
            log.metric("RailRadarFailure", 1)
            n = feeds.failure("railradar", now_utc(), f"{e.status} {e.code}")
            log.event("railradar_error", train=train, status=e.status, code=e.code, consecutive=n)
            can_wait = remaining_ms is None or remaining_ms() > (client.retry_delay_s + 30) * 1000
            if attempt == 1 and e.retryable and can_wait:
                time.sleep(client.retry_delay_s)
                continue
            return None
    return None


# ------------------------------------------------------------------------- reconcile


def reconcile(cfg: Config, store: SubStore, now: datetime) -> Dict[str, int]:
    counts = {"confirmed": 0, "gone": 0, "expired": 0, "ended": 0}
    for item in store.open_items():
        fsm = A.AlertState.from_dict(item["fsm"])
        status = store.confirmation_status(item)
        if status == "gone":
            store.close(item, "unsubscribed", now)
            counts["gone"] += 1
            log.metric("Unsubscribed", 1, Via="sns_link")
            continue
        if item["state"] == "pending":
            if status == "confirmed":
                new, _ = A.confirm(fsm)
                store.save_fsm(item, new, {"sns_subscription_arn": store.confirmed_arn(item) or PENDING_ARN, "confirmed_at": to_utc_iso(now)})
                counts["confirmed"] += 1
                log.event("subscription_confirmed", sub_id=item["sub_id"])
                log.metric("SubscriptionConfirmed", 1)
            elif now - parse(item["created_at"]) >= timedelta(hours=PENDING_EXPIRY_H):
                store.close(item, "unconfirmed_48h", now, final_state="expired")
                counts["expired"] += 1
            continue
        if now >= parse(item["connection_at"]):
            new, _ = A.close(fsm, now, "journey_ended")
            store.save_fsm(item, new)
            counts["ended"] += 1
    return counts


# ------------------------------------------------------------------------- polling


def poll_scheduled(cfg: Config, now: datetime, live: LiveStore, store_items: List[dict], remaining_ms=None) -> Dict[str, int]:
    client = _client(cfg)
    if client is None:
        return {"polled": 0, "skipped": 0, "reason": "no_api_key"}
    quota, feeds = _quota(cfg), Feeds(cfg.table_ledger)
    risk_by_sub = {i["sub_id"]: (i.get("last_p"), i.get("last_band")) for i in store_items}
    tracked = aws.table(cfg.table_tracked).scan().get("Items", [])
    states: List[polling.TrainPollState] = []
    for t in tracked:
        train, start_date = t["train_date"].split("#", 1)
        latest = live.latest(train, start_date)
        held = int(latest["delay_min"]) if latest and latest.get("delay_min") is not None else 0
        # Δ = scheduled time at the change + max(held live delay, 0) (mirrors replay)
        delta = (parse(t["at_change"]) + timedelta(minutes=max(held, 0)) - now).total_seconds() / 60
        ps = [risk_by_sub.get(s, (None, None)) for s in (t.get("subs") or [])]
        p = max([x[0] for x in ps if x[0] is not None], default=None)
        band = next((x[1] for x in ps if x[1] == "high"), next((x[1] for x in ps if x[1]), None))
        age = None
        last_poll = None
        if latest:
            last_poll = parse(latest["received_at_actual"])
            rep = latest.get("provider_report_time") if latest.get("report_time_basis") == "provider" else latest["received_at_actual"]
            age = (now - parse(rep)).total_seconds() / 60
        states.append(polling.TrainPollState(key=t["train_date"], delta_min=delta, p=p, band=band,
                                             band_only=p is None and band is not None, last_poll=last_poll, reading_age_min=age))
    lim = quota.usage(now)
    remaining = max(0, lim["limit_scheduled"] - lim["used_scheduled"])
    ist = now.astimezone(IST)
    ticks_left = max(1, int(((24 * 60) - (ist.hour * 60 + ist.minute)) // TICK_MIN))
    tick_budget = max(1, -(-remaining // ticks_left)) if remaining else 0
    policy = "a4" if cfg.railradar_plan == "developer" else "free_tier"
    plan = polling.plan_tick(now, states, policy=policy, tick_budget=tick_budget, hard_budget=remaining)
    slot = _slot(now)
    polled = 0
    for d in plan.polls:
        train, start_date = d.key.split("#", 1)
        if live.has_slot(train, start_date, slot):
            continue  # a retried tick: this slot is already written
        if _fetch_guarded(cfg, client, quota, feeds, live, train, start_date, SCHEDULED, now, sk=slot, remaining_ms=remaining_ms):
            polled += 1
    log.event("poll_tick", policy=policy, planned=len(plan.polls), polled=polled, skipped_budget=len(plan.skipped_budget), remaining=remaining)
    return {"polled": polled, "planned": len(plan.polls), "skipped": len(plan.skipped_budget)}


def ondemand(cfg: Config, reqs: List[dict], now: datetime) -> Dict[str, int]:
    client = _client(cfg)
    live = LiveStore(cfg.table_live)
    out = {"cached": 0, "fetched": 0, "denied": 0}
    if client is None:
        return out
    quota, feeds = _quota(cfg), Feeds(cfg.table_ledger)
    for r in reqs[:4]:
        train, sd = str(r.get("train", "")), str(r.get("start_date", ""))
        if not (train.isdigit() and len(train) == 5 and len(sd) == 10):
            continue
        if live.fresh_for_ondemand(train, sd, now):
            out["cached"] += 1
            continue
        if _fetch_guarded(cfg, client, quota, feeds, live, train, sd, ONDEMAND, now):
            out["fetched"] += 1
        else:
            out["denied"] += 1
    return out


# ------------------------------------------------------------------------- alerts


def _history(item: dict, action: A.Action, now: datetime) -> list:
    h = list(item.get("alerts") or [])
    h.append({"alert_id": action.alert_id, "at": to_utc_iso(now), "transition": action.transition,
              "kind": action.type, "evidence_key": action.evidence_key, "p": action.p, "band": action.band})
    return h[-10:]


def apply_observation(cfg: Config, store: SubStore, item: dict, obs: A.Observation, response_for_email, now: datetime) -> List[A.Action]:
    fsm = A.AlertState.from_dict(item["fsm"])
    new, actions = A.step(fsm, obs)
    history = list(item.get("alerts") or [])
    for a in actions:
        if a.sends_email:
            if cfg.alerts_enabled:
                store.publish(item, a, response_for_email(), now)
            history = _history({"alerts": history}, a, now)
        if a.type not in (A.A_NO_NEW_EVIDENCE, A.A_HOLD):
            log.event("fsm", sub_id=item["sub_id"], action=a.type, transition=a.transition, reason=a.reason, key=a.evidence_key)
    if new != fsm:
        try:
            store.save_fsm(item, new, {"alerts": history} if history != (item.get("alerts") or []) else None)
        except StaleVersion:
            log.event("fsm_stale_version", sub_id=item["sub_id"])
    return actions


def evaluate(cfg: Config, store: SubStore, now: datetime) -> Dict[str, int]:
    try:
        d = load_deps(cfg, now)
    except ModelUnavailable as e:
        log.event("evaluate_skipped_model_unavailable", detail=str(e))
        return {"evaluated": 0}
    n, sent = 0, 0
    for item in store.open_items():
        if item["state"] == "pending" or item.get("demo_driven"):
            continue
        try:
            req = validate_request(item["journey"])
            res = compute(req, now, d, with_alternatives=False)
        except ApiError as e:
            log.event("evaluate_journey_invalid", sub_id=item["sub_id"], code=e.code)
            continue
        acts = apply_observation(cfg, store, item, res.observation,
                                 lambda: compute(req, now, d, with_alternatives=True).response, now)
        n += 1
        sent += sum(1 for a in acts if a.sends_email)
    return {"evaluated": n, "emails": sent}


# ------------------------------------------------------------------------- A8 replay drive


def frame_observation(frame: dict, connection_time: datetime, model_version: str) -> A.Observation:
    t = parse(frame["t"])
    f = frame["fare"]
    fresh_times = tuple((leg.get("reported_at") if leg.get("fresh") else None) for leg in frame.get("feed", [])) or (None, None)
    used_live = any(fresh_times)
    delta = (connection_time - t).total_seconds() / 60
    kind = ladder.observation_kind(delta, used_live)
    return A.Observation(
        t=t, p=f.get("miss_probability"), band=f.get("risk_band"), evidence_level=f.get("evidence_level", "facts"),
        kind=kind, basis=EvidenceBasis(fresh_times, f.get("evidence_key"), None),
        fresh=used_live if kind == "live" else True, model_version=f.get("model_version", model_version),
    )


def replay_drive(cfg: Config, spec: dict, now: datetime) -> dict:
    """Feed a development-window replay into a *confirmed* subscription's real state
    machine and SNS topic (A8). Test-window replays are refused."""
    store = SubStore(cfg)
    item = store.get(str(spec.get("sub_id", "")))
    if not item or item["state"] == "pending":
        return {"error": "subscription missing or not confirmed"}
    rid, sc = str(spec.get("replay_id", "")), str(spec.get("scenario", "base"))
    doc = json.loads(aws.client("s3").get_object(Bucket=cfg.bucket, Key=f"replays/{rid}/{sc}.json")["Body"].read())
    window = (doc.get("selection") or {}).get("window") or doc.get("window")
    if window != "development":
        return {"error": "only development-window replays may drive real alerts"}
    store.table.update_item(Key={"sub_id": item["sub_id"]}, UpdateExpression="SET demo_driven = :t, demo_replay = :r",
                            ExpressionAttributeValues={":t": True, ":r": f"{rid}/{sc}"})
    conn = parse(doc["journey"]["connection_time"])
    emails = []
    for frame in doc["frames"]:
        if not frame.get("fare"):
            continue
        obs = frame_observation(frame, conn, doc.get("model_version", "replay"))
        resp = _frame_response(doc, frame)
        item = store.get(item["sub_id"])
        if item["state"] in ("closed", "expired"):
            break
        acts = apply_observation(cfg, store, item, obs, lambda: resp, now)
        emails += [a.to_dict() for a in acts if a.sends_email]
    return {"sub_id": item["sub_id"], "replay": f"{rid}/{sc}", "emails": emails}


def _frame_response(doc: dict, frame: dict) -> dict:
    f = frame["fare"]
    legs = []
    for jl, fl, feed in zip(doc["journey"]["legs"], f.get("legs", []), frame.get("feed", [])):
        legs.append({"train": jl["train"], "at": doc["journey"]["change"], "scheduled": frame["t"],
                     "delay_p10": fl.get("delay_p10"), "delay_p50": fl.get("delay_p50"), "delay_p90": fl.get("delay_p90"),
                     "live": {"delay_min": feed.get("delay_min"), "age_min": feed.get("age_min"), "age_basis": feed.get("age_basis")}})
    return {"legs": legs, "evidence_level": f.get("evidence_level"), "miss_probability": f.get("miss_probability"),
            "risk_band": f.get("risk_band"), "scheduled_slack_min": int(doc["journey"]["scheduled_slack_min"]),
            "fog_risk": None, "alternatives": [], "model_version": f.get("model_version", doc.get("model_version", "replay")),
            "predicted_at": frame["t"]}


# ------------------------------------------------------------------------- maintenance


def maintenance(cfg: Config, now: datetime) -> dict:
    """A6 expiry: 48 h after the journey ends, delete the topic and the item explicitly
    (DynamoDB TTL is only a backstop)."""
    store = SubStore(cfg)
    deleted = 0
    for item in store.all_items():
        if now >= parse(item["expires_at"]):
            store.delete(item)
            deleted += 1
    log.event("maintenance", deleted=deleted)
    return {"deleted": deleted}


# ------------------------------------------------------------------------- entry


def handler(event, context):
    cfg = Config.load()
    now = now_utc()
    remaining = getattr(context, "get_remaining_time_in_millis", None)
    if isinstance(event, dict) and "ondemand" in event:
        return ondemand(cfg, event["ondemand"], now)
    if isinstance(event, dict) and "replay_drive" in event:
        return replay_drive(cfg, event["replay_drive"], now)
    if isinstance(event, dict) and event.get("maintenance"):
        return maintenance(cfg, now)
    store = SubStore(cfg)
    out = {}
    try:
        out["reconcile"] = reconcile(cfg, store, now)
        out["poll"] = poll_scheduled(cfg, now, LiveStore(cfg.table_live), store.open_items(), remaining)
        out["evaluate"] = evaluate(cfg, store, now)
        log.metric("PollerTickSuccess", 1)
    except Exception as e:  # noqa: BLE001
        log.event("poller_tick_failed", error=type(e).__name__, detail=str(e)[:300])
        log.metric("PollerTickFailure", 1)
        raise
    log.event("tick", **out)
    return out
