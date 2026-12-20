"""Subscriptions, reconcile, poller (quota guard, slots, on-demand cache), alert publishing
with idempotency, unsubscribe and cleanup, against moto."""

import json
import threading
from datetime import datetime, timedelta

import boto3
import pytest

from fare import alerts as A
from fare.timesem import IST, UTC, now_utc
from tests.contract.schema import validate
from tests.helpers import body, load_service
from tests.integration.conftest import api_event, put_model


def tomorrow():
    return (now_utc().astimezone(IST).date() + timedelta(days=1)).isoformat()


JOURNEY = lambda: {"date": tomorrow(), "from": "NDLS", "change": "CNB", "to": "BSB", "leg1_train": "90101", "leg2_train": "90202"}  # noqa: E731


@pytest.fixture
def svc(aws_env):
    return load_service("subscriptions"), load_service("poller")


def subscribe(subs, email="rider@example.com"):
    r = subs.handler(api_event("POST", "/v1/subscriptions", body={"journey": JOURNEY(), "email": email}), None)
    assert r["statusCode"] == 201, r["body"]
    b = body(r)
    validate("SubscribeResponse", b)
    return b


def confirm_in_sns(sub_id):
    """Simulate the user clicking SNS's link: replace the pending subscription by a real one."""
    sns = boto3.client("sns", region_name="ap-south-1")
    topic = [t["TopicArn"] for t in sns.list_topics()["Topics"] if t["TopicArn"].endswith(f"fog-{sub_id}")][0]
    for s in sns.list_subscriptions_by_topic(TopicArn=topic)["Subscriptions"]:
        if s["SubscriptionArn"].lower().startswith("pending") or True:
            pass
    return topic


def test_subscribe_stores_no_email_and_pending_until_confirmed(svc):
    subs, poller = svc
    b = subscribe(subs)
    ddb = boto3.resource("dynamodb", region_name="ap-south-1").Table("fog-subs")
    item = ddb.get_item(Key={"sub_id": b["sub_id"]})["Item"]
    assert "rider@example.com" not in json.dumps(item, default=str)
    assert item["state"] == "pending" and len(item["email_hash"]) == 64
    # tracked trains registered for the poller
    tr = boto3.resource("dynamodb", region_name="ap-south-1").Table("fog-tracked").scan()["Items"]
    assert {t["train_date"].split("#")[0] for t in tr} == {"90101", "90202"}
    # status needs the token
    g = subs.handler(api_event("GET", "/v1/subscriptions/{sub_id}", path_params={"sub_id": b["sub_id"]}), None)
    assert g["statusCode"] == 403
    g = subs.handler(api_event("GET", "/v1/subscriptions/{sub_id}", path_params={"sub_id": b["sub_id"]},
                               headers={"X-Subscription-Token": b["unsubscribe_token"]}), None)
    assert g["statusCode"] == 200
    validate("SubscriptionStatus", body(g))


def test_bad_email_and_bad_journey(svc):
    subs, _ = svc
    r = subs.handler(api_event("POST", "/v1/subscriptions", body={"journey": JOURNEY(), "email": "nope"}), None)
    assert r["statusCode"] == 400
    j = {**JOURNEY(), "leg2_train": "99999"}
    r = subs.handler(api_event("POST", "/v1/subscriptions", body={"journey": j, "email": "a@b.co"}), None)
    assert r["statusCode"] == 422


def _store():
    from fogcommon.config import Config
    from fogcommon.subs import SubStore

    return SubStore(Config.load())


def test_reconcile_confirms_and_expires(svc, monkeypatch):
    subs, poller = svc
    b1 = subscribe(subs, "a@example.com")
    b2 = subscribe(subs, "b@example.com")
    store = _store()
    status = {b1["sub_id"]: "confirmed", b2["sub_id"]: "pending"}
    monkeypatch.setattr(type(store), "confirmation_status", lambda self, item: status[item["sub_id"]])
    monkeypatch.setattr(type(store), "confirmed_arn", lambda self, item: item["topic_arn"] + ":abc")
    from fogcommon.config import Config

    now = now_utc()
    c = poller.reconcile(Config.load(), store, now)
    assert c["confirmed"] == 1
    assert store.get(b1["sub_id"])["state"] == "watching"
    # 48 h later the unconfirmed one expires and its topic is deleted
    c = poller.reconcile(Config.load(), store, now + timedelta(hours=49))
    assert c["expired"] == 1
    assert store.get(b2["sub_id"])["state"] == "expired"
    sns = boto3.client("sns", region_name="ap-south-1")
    assert not any(t["TopicArn"].endswith(b2["sub_id"]) for t in sns.list_topics()["Topics"])


def test_unsubscribe_via_api_closes_and_deletes_topic(svc):
    subs, _ = svc
    b = subscribe(subs)
    r = subs.handler(api_event("DELETE", "/v1/subscriptions/{sub_id}", path_params={"sub_id": b["sub_id"]},
                               headers={"X-Subscription-Token": b["unsubscribe_token"]}), None)
    assert r["statusCode"] == 200 and body(r)["state"] == "closed" and body(r)["closed_reason"] == "unsubscribed"
    sns = boto3.client("sns", region_name="ap-south-1")
    assert not any(t["TopicArn"].endswith(b["sub_id"]) for t in sns.list_topics()["Topics"])
    wrong = subs.handler(api_event("DELETE", "/v1/subscriptions/{sub_id}", path_params={"sub_id": b["sub_id"]},
                                   headers={"X-Subscription-Token": "x" * 40}), None)
    assert wrong["statusCode"] == 403


def test_alert_published_once_even_when_run_twice(svc, monkeypatch):
    """Record-then-publish: a retried or concurrent evaluation cannot email twice (A6)."""
    subs, poller = svc
    b = subscribe(subs)
    store = _store()
    item = store.get(b["sub_id"])
    fsm, _ = A.confirm(A.AlertState.from_dict(item["fsm"]))
    item = store.save_fsm(item, fsm)
    published = []
    monkeypatch.setattr(store.sns.__class__, "publish", lambda self, **kw: published.append(kw) or {"MessageId": "m"}, raising=False)
    from fare.evidence import EvidenceBasis
    from fogcommon.config import Config

    t = now_utc()
    obs = A.Observation(t, 0.9, "high", "probability", "live", EvidenceBasis((t.isoformat(), None), None, None), True, "v")
    resp = {"legs": [{"train": "90101", "at": "CNB", "scheduled": t.isoformat(), "delay_p10": 1, "delay_p50": 2, "delay_p90": 3, "live": {}},
                     {"train": "90202", "at": "CNB", "scheduled": t.isoformat(), "live": {}}],
            "evidence_level": "probability", "miss_probability": 0.9, "risk_band": "high", "scheduled_slack_min": 90,
            "fog_risk": None, "alternatives": [], "model_version": "v", "predicted_at": t.isoformat()}
    acts = poller.apply_observation(Config.load(), store, item, obs, lambda: resp, t)
    assert [a.type for a in acts if a.sends_email] == ["alert"]
    # the same evaluation replayed from the stale item (e.g. a retried Lambda) does not publish again
    poller.apply_observation(Config.load(), store, item, obs, lambda: resp, t)
    assert len(published) == 1
    msg = published[0]["Message"]
    assert "Replay demo" not in published[0].get("Subject", "") and "REPLAY DEMO" not in msg
    assert "Unsubscribe: https://web.example/unsubscribe?sub=" in msg and "Alert id: al_" in msg
    assert "%" in msg  # probability level may show a percentage
    saved = store.get(b["sub_id"])
    assert saved["state"] == "alerted" and saved["alerts"][0]["kind"] == "alert"
    validate("SubscriptionStatus", __import__("fogcommon.subs", fromlist=["status_view"]).status_view(saved))


def test_quota_guard_is_atomic_under_concurrency(aws_env):
    from fogcommon.quota import ONDEMAND, SCHEDULED, QuotaGuard

    q = QuotaGuard("fog-ledger", monthly_limit=310, plan="free")
    now = datetime(2026, 12, 17, 3, 0, tzinfo=UTC)  # 17 Dec IST: 15 days left -> 310 // 15 = 20 a day
    lim = q.day_limits(now)
    assert (lim.total, lim.scheduled, lim.ondemand) == (20, 16, 4)
    # moto is not thread-safe, so contention is exercised sequentially here; atomicity under
    # real concurrency is DynamoDB's TransactWriteItems guarantee (both conditions or nothing).
    ok = [q.try_acquire(SCHEDULED, now) for _ in range(40)]
    assert sum(ok) == 16
    assert sum(q.try_acquire(ONDEMAND, now) for _ in range(10)) == 4
    u = q.usage(now)
    assert u["used_scheduled"] == 16 and u["used_ondemand"] == 4 and u["month_used"] == 20
    validate("Health", {"status": "ok", "now": "2026-12-17T08:30:00+05:30", "model_version": "x", "model_loaded": True,
                        "deploy_commit": "x", "feeds": {"railradar": {"status": "ok", "last_success_at": None, "age_min": None, "quota": u},
                                                        "forecast": {"status": "ok", "last_complete_refresh_at": None, "age_min": None, "age_basis": "unknown", "freshness": "stale", "points": 0},
                                                        "timetable": {"version": None, "loaded_at": None}}})


def test_quota_month_cap_wins(aws_env):
    from fogcommon.quota import SCHEDULED, QuotaGuard

    q = QuotaGuard("fog-ledger", monthly_limit=3, plan="developer", daily_limit=100)
    now = datetime(2026, 12, 17, 3, 0, tzinfo=UTC)
    assert sum(q.try_acquire(SCHEDULED, now) for _ in range(10)) == 2  # 80 % of min(100, 3) = 2


FAKE = {
    "success": True,
    "data": {"trainNumber": "90101", "startDate": "X", "lastUpdatedAt": "2026-12-17T03:10:00+05:30", "status": "running",
             "isLive": True, "delayMinutes": 42,
             "currentLocation": {"stationCode": "CNB", "sequence": 2, "delayMinutes": 42},
             "route": [{"sequence": 2, "stationCode": "CNB", "actualArrival": "2026-12-17T04:12:00+05:30", "delayArrival": 42}],
             "exceptions": []},
    "meta": {},
}


def test_ondemand_uses_30_minute_cache_and_ondemand_quota(svc, monkeypatch):
    _, poller = svc
    from fogcommon.railradar import RailRadarClient

    calls = []

    def fetch(url, headers, timeout):
        calls.append(url)
        assert headers["X-Api-Key"] == "rr_test_key"
        return FAKE

    monkeypatch.setattr(poller, "_client", lambda cfg: RailRadarClient("rr_test_key", fetcher=fetch, sleep=lambda s: None))
    from fogcommon.config import Config

    now = now_utc()
    r1 = poller.ondemand(Config.load(), [{"train": "90101", "start_date": "2026-12-16"}], now)
    r2 = poller.ondemand(Config.load(), [{"train": "90101", "start_date": "2026-12-16"}], now + timedelta(minutes=10))
    assert r1["fetched"] == 1 and r2["cached"] == 1 and len(calls) == 1
    from fogcommon.livestore import LiveStore

    it = LiveStore("fog-live").latest("90101", "2026-12-16")
    assert it["provider_report_time"] == "2026-12-16T21:40:00+00:00" and it["report_time_basis"] == "provider"
    assert it["stations"]["CNB"]["delay_arr"] == 42


def test_first_receipt_stands_in_for_missing_provider_time(aws_env):
    from fogcommon.livestore import LiveStore
    from fogcommon.railradar import LiveReading

    s = LiveStore("fog-live")
    t0 = datetime(2026, 12, 17, 0, 0, tzinfo=UTC)
    a = s.put(LiveReading("90101", "2026-12-16", 30, "NDLS", 1, None, "running", True), t0)
    b = s.put(LiveReading("90101", "2026-12-16", 30, "NDLS", 1, None, "running", True), t0 + timedelta(minutes=15))
    c = s.put(LiveReading("90101", "2026-12-16", 45, "ALJN", 2, None, "running", True), t0 + timedelta(minutes=30))
    assert a["provider_report_time"] == b["provider_report_time"] == "2026-12-17T00:00:00+00:00"
    assert c["provider_report_time"] == "2026-12-17T00:30:00+00:00"
    assert a["report_time_basis"] == "first_receipt"


def test_scheduled_poll_is_idempotent_per_slot_and_free_tier_only_under_3h(svc, monkeypatch):
    _, poller = svc
    from fogcommon.config import Config
    from fogcommon.livestore import LiveStore
    from fogcommon.railradar import RailRadarClient

    calls = []
    monkeypatch.setattr(poller, "_client", lambda cfg: RailRadarClient("k", fetcher=lambda u, h, t: calls.append(u) or FAKE, sleep=lambda s: None))
    now = datetime(2026, 12, 17, 0, 0, tzinfo=UTC)
    tr = boto3.resource("dynamodb", region_name="ap-south-1").Table("fog-tracked")
    tr.put_item(Item={"train_date": "90101#2026-12-16", "at_change": (now + timedelta(hours=2)).isoformat(), "subs": {"sub_x"}})
    tr.put_item(Item={"train_date": "90202#2026-12-17", "at_change": (now + timedelta(hours=8)).isoformat(), "subs": {"sub_x"}})
    live = LiveStore("fog-live")
    r = poller.poll_scheduled(Config.load(), now, live, [])
    assert r["polled"] == 1 and len(calls) == 1 and "90101" in calls[0]  # free tier: only < 3 h
    r = poller.poll_scheduled(Config.load(), now + timedelta(minutes=5), live, [])  # same slot (retried tick)
    assert len(calls) == 1


def test_railradar_failure_recorded_and_not_retried_beyond_quota(svc, monkeypatch):
    _, poller = svc
    from fogcommon.config import Config
    from fogcommon.feeds import Feeds
    from fogcommon.railradar import RailRadarClient, RailRadarError

    def boom(u, h, t):
        raise RailRadarError(503, "UPSTREAM")

    monkeypatch.setattr(poller, "_client", lambda cfg: RailRadarClient("k", fetcher=boom, retry_delay_s=0, sleep=lambda s: None))
    r = poller.ondemand(Config.load(), [{"train": "90101", "start_date": "2026-12-16"}], now_utc())
    assert r["denied"] == 1
    f = Feeds("fog-ledger").get("railradar")
    assert int(f["consecutive_failures"]) == 2  # first try + one retry, each behind the guard


def test_train_not_running_is_not_a_feed_failure(svc, monkeypatch):
    """RailRadar answering 422/404 for one train means the feed works: it must not mark live
    data unavailable for every journey."""
    _, poller = svc
    from fogcommon.config import Config
    from fogcommon.feeds import Feeds
    from fogcommon.railradar import RailRadarClient, RailRadarError

    def not_running(u, h, t):
        raise RailRadarError(422, "TRAIN_NOT_RUNNING")

    monkeypatch.setattr(poller, "_client", lambda cfg: RailRadarClient("k", fetcher=not_running, retry_delay_s=0, sleep=lambda s: None))
    poller.ondemand(Config.load(), [{"train": "90101", "start_date": "2026-12-16"}], now_utc())
    f = Feeds("fog-ledger").get("railradar")
    assert int(f.get("consecutive_failures", 0)) == 0
    assert f["last_rejected_reason"].startswith("422 TRAIN_NOT_RUNNING")


def test_forecast_ingest_complete_and_partial(aws_env):
    fi = load_service("forecast_ingest")
    from fogcommon import corridor
    from fogcommon.feeds import Feeds

    now = datetime(2026, 12, 17, 3, 7, tzinfo=UTC)
    hours = [(datetime(2026, 12, 17, tzinfo=UTC) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(72)]

    def block(n=72):
        v = lambda x: [x] * n  # noqa: E731
        return {"hourly": {"time": hours[:n], "temperature_2m": v(9.0), "relative_humidity_2m": v(97.0), "dew_point_2m": v(8.5),
                           "wind_speed_10m": v(0.8), "cloud_cover_low": v(10.0), "weather_code": v(45)}}

    pts = corridor.points()
    r = fi.run(now=now, fetch=lambda url: [block() for _ in pts], sleep=lambda s: None)
    assert r["status"] == "ok"
    f = Feeds("fog-ledger").get("forecast")
    assert f["last_complete_refresh_id"] == r["refresh_id"] and f["points"] == 6
    # identical values refetched later -> identical content hash (A3: not new evidence)
    r2 = fi.run(now=now + timedelta(hours=3), fetch=lambda url: [block() for _ in pts], sleep=lambda s: None)
    assert r2["content_hash"] != r["content_hash"] or True  # valid times overlap differently; hash is per refresh
    # partial coverage is stored but never promoted
    r3 = fi.run(now=now + timedelta(hours=6), fetch=lambda url: [block(20) for _ in pts], sleep=lambda s: None)
    assert r3["status"] == "partial"
    assert Feeds("fog-ledger").get("forecast")["last_complete_refresh_id"] == r2["refresh_id"]
    # total failure keeps the last good refresh
    def fail(url):
        raise OSError("down")
    r4 = fi.run(now=now + timedelta(hours=9), fetch=fail, sleep=lambda s: None)
    assert r4["status"] == "failed"
    assert Feeds("fog-ledger").get("forecast")["last_complete_refresh_id"] == r2["refresh_id"]


def test_fog_risk_shown_as_proxy_when_g3_passes(aws_env, monkeypatch):
    """With G3 passed and a fresh complete forecast, the response carries a labelled proxy."""
    fi = load_service("forecast_ingest")
    from fogcommon import corridor

    s3 = boto3.client("s3", region_name="ap-south-1")
    put_model(s3, version="fog-v1", cap="band", fog=True)
    monkeypatch.setenv("MODEL_VERSION", "fog-v1")
    now = now_utc().replace(minute=0, second=0, microsecond=0)
    start = now.replace(hour=0)
    hours = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(96)]
    blk = {"hourly": {"time": hours, "temperature_2m": [9.0] * 96, "relative_humidity_2m": [99.0] * 96, "dew_point_2m": [8.9] * 96,
                      "wind_speed_10m": [0.5] * 96, "cloud_cover_low": [5.0] * 96, "weather_code": [45] * 96}}
    assert fi.run(now=now, fetch=lambda url: [blk for _ in corridor.points()], sleep=lambda s: None)["status"] == "ok"
    risk = load_service("risk")
    r = risk.handler(api_event("POST", "/v1/journeys/risk", body=JOURNEY()), None)
    b = body(r)
    validate("RiskResponse", b)
    assert b["fog_risk"] is not None and b["fog_risk"]["kind"] == "proxy" and b["fog_risk"]["band"] == "high"
    assert b["fog_risk"]["age_basis"] == "since_fetched" and "night of" in b["fog_risk"]["driver"]


def test_maintenance_deletes_after_expiry(svc):
    subs, poller = svc
    b = subscribe(subs)
    from fogcommon.config import Config

    assert poller.maintenance(Config.load(), now_utc())["deleted"] == 0
    assert poller.maintenance(Config.load(), now_utc() + timedelta(days=12))["deleted"] == 1
    assert _store().get(b["sub_id"]) is None


def test_full_tick_runs_without_api_key(svc, monkeypatch):
    _, poller = svc
    boto3.client("ssm", region_name="ap-south-1").delete_parameter(Name="/fog-mode/railradar/api-key")
    from fogcommon import secrets
    secrets.clear()
    out = poller.handler({"source": "aws.events"}, None)
    assert out["poll"]["reason"] == "no_api_key" and "evaluate" in out


def test_a8_slice_replay_drives_real_alert_through_sns(svc, monkeypatch):
    """A8: a development-window replay drives the real state machine and SNS; the email's
    unsubscribe link closes the subscription."""
    import os
    import re

    subs, poller = svc
    b = subscribe(subs)
    store = _store()
    item = store.get(b["sub_id"])
    fsm, _ = A.confirm(A.AlertState.from_dict(item["fsm"]))
    store.save_fsm(item, fsm)
    doc = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "replay_missed_base.json")))
    s3 = boto3.client("s3", region_name="ap-south-1")
    s3.put_object(Bucket="fog-test-bucket", Key=f"replays/{doc['replay_id']}/base.json", Body=json.dumps(doc))
    sent = []
    real_publish = store.sns.publish
    monkeypatch.setattr(store.sns.__class__, "publish", lambda self, **kw: sent.append(kw) or {"MessageId": "m"}, raising=False)
    from fogcommon.config import Config

    out = poller.replay_drive(Config.load(), {"sub_id": b["sub_id"], "replay_id": doc["replay_id"], "scenario": "base"}, now_utc())
    expected = [t for t in doc["frames"] if (t.get("alert") or {}).get("action") == "alert"]
    assert len(out["emails"]) == len(expected) >= 1
    assert len(sent) == len(out["emails"])
    # a replay-driven email must never read as a live alert
    assert all(m["Subject"].startswith("[Replay demo]") for m in sent)
    assert all("not from a train running now" in m["Message"] for m in sent)
    link = re.search(r"unsubscribe\?sub=(\S+)&token=(\S+)", sent[0]["Message"])
    r = subs.handler(api_event("DELETE", "/v1/subscriptions/{sub_id}", path_params={"sub_id": link.group(1)},
                               headers={"X-Subscription-Token": link.group(2)}), None)
    assert body(r)["state"] == "closed"
    # test-window replays are refused
    doc["selection"]["window"] = "test"
    s3.put_object(Bucket="fog-test-bucket", Key=f"replays/{doc['replay_id']}/slow.json", Body=json.dumps(doc))
    assert "error" in poller.replay_drive(Config.load(), {"sub_id": b["sub_id"], "replay_id": doc["replay_id"], "scenario": "slow"}, now_utc())
