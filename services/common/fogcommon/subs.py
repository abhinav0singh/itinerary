"""Subscriptions (V4.1 A6): one SNS topic per subscription, confirmation reconcile,
unsubscribe, expiry and alert publishing with an idempotent ledger.

subscriptions item (pk sub_id):
  journey_id, journey (validated request, for re-evaluation), email_hash (salted HMAC),
  topic_arn, sns_subscription_arn ('PendingConfirmation' until clicked), state
  (pending|watching|elevated|alerted|cleared|closed|expired), fsm (AlertState dict),
  version (conditional-update counter == fsm.version), lang, created_at,
  connection_at (leg 2 scheduled departure), journey_end (leg 2 scheduled arrival),
  expires_at (journey_end + 48 h), ttl (backstop only), alerts (history), last_p, last_band

The email address itself lives only in the SNS subscription. The unsubscribe token is
an HMAC of the sub_id under the app secret, so it is never stored and can be embedded in
every email.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets as pysecrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from botocore.exceptions import ClientError

from fare.alerts import Action, AlertState, initial_state
from fare.timesem import parse, to_ist_iso, to_utc_iso
from fogcommon import aws, log, secrets

PENDING_ARN = "PendingConfirmation"
PENDING_EXPIRY_H = 48
POST_JOURNEY_H = 48


def _secret(cfg) -> bytes:
    v = secrets.get(cfg.email_salt_param)
    if not v:
        raise RuntimeError("app secret not configured")
    return v.encode()


def email_hash(cfg, email: str) -> str:
    return hmac.new(_secret(cfg), b"email|" + email.strip().lower().encode(), hashlib.sha256).hexdigest()


def token_for(cfg, sub_id: str) -> str:
    return hmac.new(_secret(cfg), b"unsub|" + sub_id.encode(), hashlib.sha256).hexdigest()[:40]


def token_ok(cfg, sub_id: str, token: Optional[str]) -> bool:
    return bool(token) and hmac.compare_digest(token_for(cfg, sub_id), token)


def new_sub_id() -> str:
    return "sub_" + pysecrets.token_hex(10)


def _to_ddb(v):
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, dict):
        return {k: _to_ddb(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_to_ddb(x) for x in v]
    return v


def _from_ddb(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: _from_ddb(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_from_ddb(x) for x in v]
    return v


class StaleVersion(Exception):
    pass


class SubStore:
    def __init__(self, cfg):
        self.cfg = cfg

    @property
    def table(self):
        return aws.table(self.cfg.table_subs)

    @property
    def sns(self):
        return aws.client("sns")

    # ------------------------------------------------------------------ create
    def create(self, journey_req: dict, journey_id: str, email: str, lang: str, connection_at: datetime,
               journey_end: datetime, now: datetime) -> dict:
        sub_id = new_sub_id()
        topic = self.sns.create_topic(
            Name=f"{self.cfg.topic_prefix}{sub_id}",
            Tags=[{"Key": "app", "Value": "fog-mode"}, {"Key": "sub_id", "Value": sub_id}],
        )["TopicArn"]
        try:
            sub_arn = self.sns.subscribe(TopicArn=topic, Protocol="email", Endpoint=email, ReturnSubscriptionArn=True)["SubscriptionArn"]
        except Exception:
            self.sns.delete_topic(TopicArn=topic)
            raise
        if sub_arn.lower().startswith("pending"):
            sub_arn = PENDING_ARN
        expires = journey_end + timedelta(hours=POST_JOURNEY_H)
        fsm = initial_state(confirmed=False, sub_id=sub_id)
        item = {
            "sub_id": sub_id,
            "journey_id": journey_id,
            "journey": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in journey_req.items()},
            "email_hash": email_hash(self.cfg, email),
            "topic_arn": topic,
            "sns_subscription_arn": sub_arn,
            "state": fsm.state,
            "fsm": fsm.to_dict(),
            "version": fsm.version,
            "lang": lang,
            "created_at": to_utc_iso(now),
            "connection_at": to_utc_iso(connection_at),
            "journey_end": to_utc_iso(journey_end),
            "expires_at": to_utc_iso(expires),
            "ttl": int((expires + timedelta(hours=6)).timestamp()),
            "alerts": [],
        }
        self.table.put_item(Item=_to_ddb(item), ConditionExpression="attribute_not_exists(sub_id)")
        log.event("subscription_created", sub_id=sub_id, journey_id=journey_id)
        log.metric("SubscriptionCreated", 1)
        return item

    def get(self, sub_id: str) -> Optional[dict]:
        it = self.table.get_item(Key={"sub_id": sub_id}, ConsistentRead=True).get("Item")
        return _from_ddb(it) if it else None

    def open_items(self) -> List[dict]:
        items, kw = [], {}
        while True:
            r = self.table.scan(**kw)
            items += [_from_ddb(i) for i in r.get("Items", []) if i.get("state") not in ("closed", "expired")]
            if "LastEvaluatedKey" not in r:
                return items
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def all_items(self) -> List[dict]:
        items, kw = [], {}
        while True:
            r = self.table.scan(**kw)
            items += [_from_ddb(i) for i in r.get("Items", [])]
            if "LastEvaluatedKey" not in r:
                return items
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    # ------------------------------------------------------------------ fsm persistence
    def save_fsm(self, item: dict, new: AlertState, extra: Optional[dict] = None, state_override: Optional[str] = None) -> dict:
        """Conditional on the stored version: a concurrent or retried run cannot apply the
        same transition twice."""
        old_v = int(item.get("version", 0))
        state = state_override or new.state
        names = {"#st": "state", "#v": "version", "#f": "fsm"}
        values = {":st": state, ":nv": new.version, ":f": _to_ddb(new.to_dict()), ":ov": old_v,
                  ":lp": _to_ddb(new.last_p), ":lb": new.last_band}
        sets = ["#st = :st", "#v = :nv", "#f = :f", "last_p = :lp", "last_band = :lb"]
        for i, (k, v) in enumerate((extra or {}).items()):
            names[f"#x{i}"] = k
            values[f":x{i}"] = _to_ddb(v)
            sets.append(f"#x{i} = :x{i}")
        try:
            self.table.update_item(
                Key={"sub_id": item["sub_id"]},
                UpdateExpression="SET " + ", ".join(sets),
                ConditionExpression="#v = :ov",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise StaleVersion(item["sub_id"])
            raise
        item = dict(item)
        item.update({"state": state, "version": new.version, "fsm": new.to_dict(), "last_p": new.last_p, "last_band": new.last_band})
        item.update(extra or {})
        return item

    # ------------------------------------------------------------------ SNS lifecycle
    def confirmation_status(self, item: dict) -> str:
        """'confirmed' | 'pending' | 'gone' from the topic's subscription list (A6 reconcile)."""
        try:
            subs = self.sns.list_subscriptions_by_topic(TopicArn=item["topic_arn"]).get("Subscriptions", [])
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NotFound", "NotFoundException"):
                return "gone"
            raise
        if not subs:
            return "gone"
        arns = [s.get("SubscriptionArn", "") for s in subs if s.get("Protocol") == "email"]
        if any(a and not a.lower().startswith("pending") and a != "Deleted" for a in arns):
            return "confirmed"
        if any(a.lower().startswith("pending") for a in arns):
            return "pending"
        return "gone"

    def confirmed_arn(self, item: dict) -> Optional[str]:
        subs = self.sns.list_subscriptions_by_topic(TopicArn=item["topic_arn"]).get("Subscriptions", [])
        for s in subs:
            a = s.get("SubscriptionArn", "")
            if a and not a.lower().startswith("pending") and a != "Deleted":
                return a
        return None

    def teardown(self, item: dict) -> None:
        """Unsubscribe and delete the topic. Idempotent."""
        arn = item.get("sns_subscription_arn")
        if arn and arn != PENDING_ARN:
            try:
                self.sns.unsubscribe(SubscriptionArn=arn)
            except ClientError:
                pass
        try:
            self.sns.delete_topic(TopicArn=item["topic_arn"])
        except ClientError:
            pass

    def close(self, item: dict, reason: str, now: datetime, final_state: str = "closed") -> None:
        self.teardown(item)
        self.table.update_item(
            Key={"sub_id": item["sub_id"]},
            UpdateExpression="SET #st = :st, closed_reason = :r, closed_at = :t",
            ExpressionAttributeNames={"#st": "state"},
            ExpressionAttributeValues={":st": final_state, ":r": reason, ":t": to_utc_iso(now)},
        )
        log.event("subscription_closed", sub_id=item["sub_id"], reason=reason, state=final_state)

    def delete(self, item: dict) -> None:
        self.teardown(item)
        self.table.delete_item(Key={"sub_id": item["sub_id"]})

    # ------------------------------------------------------------------ alerts
    def publish(self, item: dict, action: Action, response: dict, now: datetime) -> bool:
        """Record-then-publish (A6). Returns True if this call published.

        A conditional put on ledger alert#<alert_id> happens before publishing, so retries
        and concurrent runs never publish the same alert twice. A crash between publish
        and the 'published' mark can cause one repeat; each email shows its alert id."""
        ledger = aws.table(self.cfg.table_ledger)
        key = {"pk": f"alert#{action.alert_id}"}
        try:
            ledger.put_item(
                Item={"pk": key["pk"], "sub_id": item["sub_id"], "transition": action.transition, "status": "recorded",
                      "recorded_at": to_utc_iso(now), "ttl": int((now + timedelta(days=7)).timestamp())},
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                log.event("alert_duplicate_suppressed", sub_id=item["sub_id"], alert_id=action.alert_id)
                return False
            raise
        from fogcommon.messages import render_email

        subject, body = render_email(self.cfg, item, action, response, token_for(self.cfg, item["sub_id"]))
        self.sns.publish(TopicArn=item["topic_arn"], Subject=subject[:99], Message=body)
        ledger.update_item(Key=key, UpdateExpression="SET #s = :p, published_at = :t",
                           ExpressionAttributeNames={"#s": "status"},
                           ExpressionAttributeValues={":p": "published", ":t": to_utc_iso(now)})
        log.event("alert_published", sub_id=item["sub_id"], alert_id=action.alert_id, type=action.type, transition=action.transition)
        log.metric("AlertPublished", 1, Kind=action.type)
        return True


def status_view(item: dict) -> dict:
    return {
        "sub_id": item["sub_id"],
        "journey_id": item["journey_id"],
        "state": item["state"],
        "closed_reason": item.get("closed_reason"),
        "alerts_sent": int((item.get("fsm") or {}).get("alerts_sent", 0)),
        "last_alert_at": to_ist_iso(item["fsm"]["last_alert_at"]) if (item.get("fsm") or {}).get("last_alert_at") else None,
        "last_p": item.get("last_p"),
        "last_band": item.get("last_band"),
        "expires_at": to_ist_iso(item["expires_at"]),
        "alerts": [
            {**a, "at": to_ist_iso(a["at"])} for a in item.get("alerts") or []
        ],
    }
