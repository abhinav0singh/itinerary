"""Seed a Fog Mode stack (real AWS or moto) with model files, replays and the timetable.

    python tools/seed_data.py --bucket <DataBucket> --timetable-table <T> --ledger-table <L> \
        --models <dir with baseline-v1/, fare-v1/> --replays web/public/replays [--app-secret]

- models/<version>/<file> for every model directory (manifest.json must be present).
- replays/index.json and replays/<id>/<scenario>.json from the replay engine's output.
- the timetable table from <models>/<version>/timetable.json (first model dir that has one,
  or --timetable FILE).
- --app-secret creates the SSM SecureString /fog-mode/app-secret with a random value if it
  does not exist yet (never overwrites it, never prints it).

Uses the default boto3 credentials and region. Idempotent: re-running replaces the files.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys

import boto3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import load_timetable  # noqa: E402


def upload_models(s3, bucket: str, models_dir: str) -> list[str]:
    versions = []
    for v in sorted(os.listdir(models_dir)):
        d = os.path.join(models_dir, v)
        if not os.path.isfile(os.path.join(d, "manifest.json")):
            continue
        for f in sorted(os.listdir(d)):
            p = os.path.join(d, f)
            if os.path.isfile(p):
                s3.upload_file(p, bucket, f"models/{v}/{f}")
        versions.append(v)
    return versions


def upload_replays(s3, bucket: str, replays_dir: str) -> int:
    idx = json.load(open(os.path.join(replays_dir, "index.json")))
    n = 0
    for r in idx["replays"]:
        for sc in r["scenarios"]:
            p = os.path.join(replays_dir, r["replay_id"], f"{sc}.json")
            s3.upload_file(p, bucket, f"replays/{r['replay_id']}/{sc}.json", ExtraArgs={"ContentType": "application/json"})
            n += 1
    s3.put_object(Bucket=bucket, Key="replays/index.json", Body=json.dumps(idx).encode(), ContentType="application/json")
    return n


def ensure_app_secret(ssm, name: str = "/fog-mode/app-secret") -> bool:
    try:
        ssm.get_parameter(Name=name)
        return False
    except ssm.exceptions.ParameterNotFound:
        ssm.put_parameter(Name=name, Value=secrets.token_hex(32), Type="SecureString")
        return True


def seed(bucket: str, timetable_table: str, ledger_table: str, models_dir: str | None,
         replays_dir: str | None, timetable: str | None = None, app_secret: bool = False) -> dict:
    s3 = boto3.client("s3")
    out: dict = {}
    if models_dir:
        out["models"] = upload_models(s3, bucket, models_dir)
        if not timetable:
            for v in out["models"]:
                p = os.path.join(models_dir, v, "timetable.json")
                if os.path.isfile(p):
                    timetable = p
                    break
    if replays_dir:
        out["replay_files"] = upload_replays(s3, bucket, replays_dir)
    if timetable:
        doc = json.load(open(timetable))
        out["trains"] = load_timetable.load(doc, timetable_table, ledger_table, boto3.resource("dynamodb"))
        out["timetable_version"] = doc["timetable_version"]
    if app_secret:
        out["app_secret_created"] = ensure_app_secret(boto3.client("ssm"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--timetable-table", required=True)
    ap.add_argument("--ledger-table", required=True)
    ap.add_argument("--models")
    ap.add_argument("--replays")
    ap.add_argument("--timetable")
    ap.add_argument("--app-secret", action="store_true")
    a = ap.parse_args()
    print(json.dumps(seed(a.bucket, a.timetable_table, a.ledger_table, a.models, a.replays, a.timetable, a.app_secret)))


if __name__ == "__main__":
    main()
