"""tools/seed_data.py: models, replays and timetable land where the Lambdas read them."""

import json
import os
import sys

import boto3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import seed_data  # noqa: E402


def _tt(version, numbers):
    return {"timetable_version": version, "trains": [
        {"number": n, "name": f"T{n}", "origin": "NDLS", "verified": True, "running_days": ["mon"],
         "stops": [{"seq": 1, "station_code": "NDLS", "sched_dep": "10:00", "dep_day_offset": 0, "distance_km": 0.0},
                   {"seq": 2, "station_code": "CNB", "sched_arr": "15:00", "arr_day_offset": 0, "distance_km": 440.5}]}
        for n in numbers]}


def test_seed_uploads_and_replaces_timetable(aws_env, tmp_path):
    m = tmp_path / "models" / "fare-x"
    m.mkdir(parents=True)
    (m / "manifest.json").write_text(json.dumps({"version": "fare-x"}))
    (m / "timetable.json").write_text(json.dumps(_tt("tt-1", ["91001", "91002"])))
    (tmp_path / "models" / "notes").mkdir()  # no manifest -> skipped
    rp = tmp_path / "replays"
    (rp / "rp_1").mkdir(parents=True)
    (rp / "rp_1" / "base.json").write_text("{}")
    (rp / "index.json").write_text(json.dumps({"replays": [{"replay_id": "rp_1", "scenarios": ["base"]}]}))

    out = seed_data.seed("fog-test-bucket", "fog-timetable", "fog-ledger", str(tmp_path / "models"), str(rp), app_secret=True)
    assert out == {"models": ["fare-x"], "replay_files": 1, "trains": 2, "timetable_version": "tt-1", "app_secret_created": False}

    s3 = boto3.client("s3")
    keys = {o["Key"] for o in s3.list_objects_v2(Bucket="fog-test-bucket")["Contents"]}
    assert {"models/fare-x/manifest.json", "models/fare-x/timetable.json", "replays/index.json", "replays/rp_1/base.json"} <= keys

    t = boto3.resource("dynamodb").Table("fog-timetable")
    trains = {i["train"] for i in t.scan()["Items"]}
    assert {"91001", "91002"} <= trains

    # a new timetable version removes trains that disappeared
    p = tmp_path / "tt2.json"
    p.write_text(json.dumps(_tt("tt-2", ["91001"])))
    seed_data.seed("fog-test-bucket", "fog-timetable", "fog-ledger", None, None, timetable=str(p))
    assert {i["train"] for i in t.scan()["Items"]} == {"91001"}
    assert boto3.resource("dynamodb").Table("fog-ledger").get_item(Key={"pk": "feed#timetable"})["Item"]["version"] == "tt-2"


def test_app_secret_created_once(aws_env):
    ssm = boto3.client("ssm")
    ssm.delete_parameter(Name="/fog-mode/app-secret")
    assert seed_data.ensure_app_secret(ssm) is True
    v = ssm.get_parameter(Name="/fog-mode/app-secret", WithDecryption=True)["Parameter"]["Value"]
    assert seed_data.ensure_app_secret(ssm) is False
    assert ssm.get_parameter(Name="/fog-mode/app-secret", WithDecryption=True)["Parameter"]["Value"] == v
