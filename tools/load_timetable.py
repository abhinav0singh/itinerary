"""Load the data pipeline's timetable.json into the DynamoDB timetable table.

    python tools/load_timetable.py timetable.json --table <TimetableTableName> --ledger <LedgerTableName>

timetable.json (written by data/ from the NTES config, A7):
{
  "timetable_version": "ntes-2026-12-16-<sha8>",
  "trains": [
    {"number": "12302", "name": "...", "origin": "HWH", "category": "Rajdhani", "verified": true,
     "running_days": ["mon", ...], "latest_observed_run": "2026-12-15", "runs_28d": 24,
     "stops": [{"seq": 1, "station_code": "NDLS", "station_name": "New Delhi", "sched_arr": null,
                "sched_dep": "16:55", "arr_day_offset": 0, "dep_day_offset": 0, "distance_km": 0}, ...]}
  ]
}
Times are IST HH:MM; day offsets count days from the run's start date. Trains absent from
the new file are deleted, so the table always equals one timetable version.
"""

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal

import boto3


def items(doc):
    v = doc["timetable_version"]
    for t in doc["trains"]:
        yield {"train": t["number"], "seq": 0, "name": t["name"], "origin": t["origin"], "category": t.get("category"),
               "verified": bool(t["verified"]), "running_days": t["running_days"],
               "latest_observed_run": t.get("latest_observed_run"), "runs_28d": t.get("runs_28d"), "timetable_version": v}
        for s in t["stops"]:
            yield {"train": t["number"], **{k: (Decimal(str(x)) if isinstance(x, float) else x) for k, x in s.items() if x is not None}}


def load(doc: dict, table: str, ledger: str, ddb=None) -> int:
    """Replace the timetable table's contents with one timetable version; returns train count."""
    ddb = ddb or boto3.resource("dynamodb")
    t = ddb.Table(table)
    new = list(items(doc))
    keep = {(i["train"], int(i["seq"])) for i in new}
    old = []
    kw = {"ProjectionExpression": "train, seq"}
    while True:
        r = t.scan(**kw)
        old += r["Items"]
        if "LastEvaluatedKey" not in r:
            break
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
    with t.batch_writer() as bw:
        for i in new:
            bw.put_item(Item={k: v for k, v in i.items() if v is not None})
        for o in old:
            if (o["train"], int(o["seq"])) not in keep:
                bw.delete_item(Key={"train": o["train"], "seq": o["seq"]})
    ddb.Table(ledger).put_item(Item={"pk": "feed#timetable", "version": doc["timetable_version"],
                                     "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     "trains": len(doc["trains"])})
    return len(doc["trains"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--table", required=True)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--region", default="ap-south-1")
    a = ap.parse_args()
    doc = json.load(open(a.path))
    n = load(doc, a.table, a.ledger, boto3.resource("dynamodb", region_name=a.region))
    print(f"loaded {n} trains, version {doc['timetable_version']}")


if __name__ == "__main__":
    main()
