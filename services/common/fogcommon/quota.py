"""A4 global atomic quota guard for RailRadar calls.

Before every RailRadar call, one DynamoDB transaction adds 1 to
    quota#<YYYY-MM>                    only if below the month's limit, and to
    quota#<YYYY-MM-DD>#<bucket>        only if below that bucket's share of today's limit
where bucket is ``scheduled`` (80 % of the day) or ``ondemand`` (20 %). A failed condition
means no call. Because both counters move in one transaction, concurrent Lambdas can
never overspend and never leak a half-counted call.

Today's limit is fixed at the first acquire of the day (stored in quota#<date>):
    free tier:  (monthly limit - calls used this month before today) // days left in month
    developer:  RAILRADAR_DAILY_LIMIT, still capped by what is left in the month
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from botocore.exceptions import ClientError

from fare.timesem import IST
from fogcommon import aws

SCHEDULED = "scheduled"
ONDEMAND = "ondemand"
SCHEDULED_SHARE = 0.8


@dataclass(frozen=True)
class DayLimits:
    date: str
    total: int
    scheduled: int
    ondemand: int


def _ist_day(now: datetime) -> tuple[str, str, int]:
    d = now.astimezone(IST)
    days_in_month = calendar.monthrange(d.year, d.month)[1]
    return d.strftime("%Y-%m-%d"), d.strftime("%Y-%m"), days_in_month - d.day + 1


def split(total: int) -> tuple[int, int]:
    sched = int(total * SCHEDULED_SHARE)
    return sched, total - sched


class QuotaGuard:
    def __init__(self, table_name: str, monthly_limit: int, plan: str = "free", daily_limit: int = 0):
        self.table_name = table_name
        self.monthly_limit = monthly_limit
        self.plan = plan
        self.daily_limit = daily_limit

    @property
    def table(self):
        return aws.table(self.table_name)

    # ------------------------------------------------------------------ limits
    def _month_used(self, month: str) -> int:
        it = self.table.get_item(Key={"pk": f"quota#{month}"}, ConsistentRead=True).get("Item")
        return int(it.get("count", 0)) if it else 0

    def day_limits(self, now: datetime) -> DayLimits:
        day, month, days_left = _ist_day(now)
        key = {"pk": f"quota#{day}"}
        it = self.table.get_item(Key=key, ConsistentRead=True).get("Item")
        if it and "limit" in it:
            total = int(it["limit"])
        else:
            remaining = max(0, self.monthly_limit - self._month_used(month))
            if self.plan == "developer" and self.daily_limit > 0:
                total = min(self.daily_limit, remaining)
            else:
                total = remaining // max(1, days_left)
            try:
                self.table.put_item(
                    Item={"pk": key["pk"], "limit": total, "set_at": now.isoformat()},
                    ConditionExpression="attribute_not_exists(pk)",
                )
            except ClientError as e:  # another Lambda fixed it first: use theirs
                if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
                total = int(self.table.get_item(Key=key, ConsistentRead=True)["Item"]["limit"])
        s, o = split(total)
        return DayLimits(day, total, s, o)

    # ------------------------------------------------------------------ acquire
    def try_acquire(self, bucket: str, now: datetime) -> bool:
        """Atomically reserve one call. Returns False (and changes nothing) if any limit
        would be exceeded."""
        if bucket not in (SCHEDULED, ONDEMAND):
            raise ValueError(bucket)
        lim = self.day_limits(now)
        cap = lim.scheduled if bucket == SCHEDULED else lim.ondemand
        if cap <= 0:
            return False
        _, month, _ = _ist_day(now)
        client = aws.client("dynamodb")
        try:
            client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.table_name,
                            "Key": {"pk": {"S": f"quota#{month}"}},
                            "UpdateExpression": "ADD #c :one",
                            "ConditionExpression": "attribute_not_exists(#c) OR #c < :lim",
                            "ExpressionAttributeNames": {"#c": "count"},
                            "ExpressionAttributeValues": {":one": {"N": "1"}, ":lim": {"N": str(self.monthly_limit)}},
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.table_name,
                            "Key": {"pk": {"S": f"quota#{lim.date}#{bucket}"}},
                            "UpdateExpression": "ADD #c :one SET #l = :lim",
                            "ConditionExpression": "attribute_not_exists(#c) OR #c < :lim",
                            "ExpressionAttributeNames": {"#c": "count", "#l": "limit"},
                            "ExpressionAttributeValues": {":one": {"N": "1"}, ":lim": {"N": str(cap)}},
                        }
                    },
                ]
            )
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("TransactionCanceledException", "ConditionalCheckFailedException"):
                return False
            raise

    def usage(self, now: datetime) -> dict:
        lim = self.day_limits(now)
        _, month, _ = _ist_day(now)

        def _count(pk: str) -> int:
            it = self.table.get_item(Key={"pk": pk}).get("Item")
            return int(it.get("count", 0)) if it else 0

        return {
            "date": lim.date,
            "used_scheduled": _count(f"quota#{lim.date}#{SCHEDULED}"),
            "limit_scheduled": lim.scheduled,
            "used_ondemand": _count(f"quota#{lim.date}#{ONDEMAND}"),
            "limit_ondemand": lim.ondemand,
            "month_used": _count(f"quota#{month}"),
            "month_limit": self.monthly_limit,
        }
