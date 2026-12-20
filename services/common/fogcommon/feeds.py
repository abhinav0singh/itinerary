"""Feed status records in the ledger table (pk feed#<name>), read by /v1/health and alarms."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fogcommon import aws


class Feeds:
    def __init__(self, table_name: str):
        self.table_name = table_name

    @property
    def table(self):
        return aws.table(self.table_name)

    def get(self, name: str) -> dict:
        return self.table.get_item(Key={"pk": f"feed#{name}"}).get("Item") or {}

    def success(self, name: str, at: datetime, **fields) -> None:
        names = {"#s": "last_success_at", "#f": "consecutive_failures"}
        values = {":s": at.isoformat(), ":z": 0}
        sets = ["#s = :s", "#f = :z"]
        for i, (k, v) in enumerate(fields.items()):
            names[f"#k{i}"] = k
            values[f":v{i}"] = v
            sets.append(f"#k{i} = :v{i}")
        self.table.update_item(
            Key={"pk": f"feed#{name}"},
            UpdateExpression="SET " + ", ".join(sets),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    def note(self, name: str, at: datetime, reason: str) -> None:
        """The provider answered but refused one lookup (unknown train, not running that
        date). The feed itself works, so this does not count as a failure."""
        self.table.update_item(
            Key={"pk": f"feed#{name}"},
            UpdateExpression="SET last_rejected_at = :t, last_rejected_reason = :r",
            ExpressionAttributeValues={":t": at.isoformat(), ":r": reason[:200]},
        )

    def failure(self, name: str, at: datetime, reason: str) -> int:
        r = self.table.update_item(
            Key={"pk": f"feed#{name}"},
            UpdateExpression="SET last_failure_at = :t, last_failure_reason = :r ADD consecutive_failures :one",
            ExpressionAttributeValues={":t": at.isoformat(), ":r": reason[:200], ":one": 1},
            ReturnValues="UPDATED_NEW",
        )
        return int(r["Attributes"]["consecutive_failures"])
