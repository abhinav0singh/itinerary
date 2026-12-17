"""live_status table: one item per stored reading.

pk  train_date  = "<train>#<start_date>"
sk  received_at = UTC ISO receipt time (scheduled polls use the 15-min slot time, so a
                  retried tick cannot write twice; the write is conditional)
TTL 72 h.

provider_report_time: RailRadar's lastUpdatedAt. If the provider gives none (E2), it is
the receipt time of the *first* poll that returned this reading's content, so an
unchanged reading is never new evidence (A3). ``report_time_basis`` records which.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from fare.timesem import parse, to_utc_iso
from fogcommon import aws
from fogcommon.railradar import LiveReading

TTL_H = 72
ONDEMAND_CACHE_MIN = 30


def pk(train: str, start_date: str) -> str:
    return f"{train}#{start_date}"


def _clean(v):
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if x is not None}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


class LiveStore:
    def __init__(self, table_name: str):
        self.table_name = table_name

    @property
    def table(self):
        return aws.table(self.table_name)

    def latest(self, train: str, start_date: str) -> Optional[dict]:
        r = self.table.query(
            KeyConditionExpression=Key("train_date").eq(pk(train, start_date)),
            ScanIndexForward=False,
            Limit=1,
        )
        items = r.get("Items") or []
        return items[0] if items else None

    def has_slot(self, train: str, start_date: str, slot_iso: str) -> bool:
        r = self.table.get_item(Key={"train_date": pk(train, start_date), "received_at": slot_iso})
        return "Item" in r

    def fresh_for_ondemand(self, train: str, start_date: str, now: datetime) -> Optional[dict]:
        """30-minute on-demand cache (A4): a reading received within 30 min is reused."""
        it = self.latest(train, start_date)
        if it and parse(it["received_at_actual"]) >= now - timedelta(minutes=ONDEMAND_CACHE_MIN):
            return it
        return None

    def put(self, reading: LiveReading, received_at: datetime, sk: Optional[str] = None, source: str = "scheduled") -> dict:
        prev = self.latest(reading.train, reading.start_date)
        chash = reading.content_hash()
        if reading.provider_report_time:
            rpt, basis = reading.provider_report_time, "provider"
        elif prev is not None and prev.get("content_hash") == chash:
            rpt, basis = prev.get("provider_report_time"), "first_receipt"
        else:
            rpt, basis = to_utc_iso(received_at), "first_receipt"
        item = _clean(
            {
                "train_date": pk(reading.train, reading.start_date),
                "received_at": sk or to_utc_iso(received_at),
                "received_at_actual": to_utc_iso(received_at),
                "provider_report_time": rpt,
                "report_time_basis": basis,
                "delay_min": reading.delay_min,
                "last_station": reading.last_station,
                "last_seq": reading.last_seq,
                "status": reading.status,
                "is_live": reading.is_live,
                "exceptions": reading.exceptions,
                "stations": reading.stations,
                "content_hash": chash,
                "source": source,
                "ttl": int((received_at + timedelta(hours=TTL_H)).timestamp()),
            }
        )
        try:
            self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(received_at)")
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        return item
