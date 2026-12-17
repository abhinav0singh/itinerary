import json
import os

import boto3
import pytest
from moto import mock_aws

from tests import fixtures as F

TABLES = {
    "TABLE_LIVE": ("fog-live", [("train_date", "S", "HASH"), ("received_at", "S", "RANGE")]),
    "TABLE_FORECAST": ("fog-forecast", [("point_id", "S", "HASH"), ("sk", "S", "RANGE")]),
    "TABLE_TRACKED": ("fog-tracked", [("train_date", "S", "HASH")]),
    "TABLE_SUBS": ("fog-subs", [("sub_id", "S", "HASH")]),
    "TABLE_TIMETABLE": ("fog-timetable", [("train", "S", "HASH"), ("seq", "N", "RANGE")]),
    "TABLE_LEDGER": ("fog-ledger", [("pk", "S", "HASH")]),
}


@pytest.fixture
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    for env, (name, _) in TABLES.items():
        monkeypatch.setenv(env, name)
    monkeypatch.setenv("BUCKET", "fog-test-bucket")
    monkeypatch.setenv("MODEL_VERSION", "baseline-test")
    monkeypatch.setenv("WEB_BASE_URL", "https://web.example")
    monkeypatch.setenv("RETRY_DELAY_S", "0")
    with mock_aws():
        from fogcommon import aws, engine, timetable

        aws.reset()
        engine.clear()
        timetable.clear_cache()
        ddb = boto3.client("dynamodb", region_name="ap-south-1")
        for name, keys in TABLES.values():
            ddb.create_table(
                TableName=name,
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[{"AttributeName": k, "AttributeType": t} for k, t, _ in keys],
                KeySchema=[{"AttributeName": k, "KeyType": r} for k, _, r in keys],
            )
        res = boto3.resource("dynamodb", region_name="ap-south-1")
        with res.Table("fog-timetable").batch_writer() as bw:
            for it in F.timetable_items():
                bw.put_item(Item=it)
        s3 = boto3.client("s3", region_name="ap-south-1")
        s3.create_bucket(Bucket="fog-test-bucket", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        put_model(s3)
        ssm = boto3.client("ssm", region_name="ap-south-1")
        ssm.put_parameter(Name="/fog-mode/app-secret", Value="test-secret-value-0123456789", Type="SecureString")
        ssm.put_parameter(Name="/fog-mode/railradar/api-key", Value="rr_test_key", Type="SecureString")
        yield
        aws.reset()
        engine.clear()
        timetable.clear_cache()


def put_model(s3, **kw):
    m = F.manifest(**kw)
    v = m["version"]
    s3.put_object(Bucket="fog-test-bucket", Key=f"models/{v}/manifest.json", Body=json.dumps(m))
    s3.put_object(Bucket="fog-test-bucket", Key=f"models/{v}/baseline.json", Body=json.dumps(F.baseline_model()))


def api_event(method, resource, body=None, path_params=None, headers=None, qs=None):
    return {
        "httpMethod": method,
        "resource": resource,
        "path": resource,
        "body": None if body is None else json.dumps(body),
        "pathParameters": path_params,
        "queryStringParameters": qs,
        "headers": headers or {},
        "isBase64Encoded": False,
    }
