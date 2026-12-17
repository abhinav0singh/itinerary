"""Local mock of the Fog Mode API for frontend work, no AWS account needed.

Runs the *real* Lambda handlers in-process against moto (in-memory DynamoDB/S3/SNS/SSM)
seeded with SYNTHETIC fixtures (train numbers 9xxxx). Responses therefore follow the
real contract and evidence-ladder rules.

    pip install -r requirements-dev.txt
    python tools/mock_api.py --port 3001 [--cap probability|band|facts] [--fog]

Then set NEXT_PUBLIC_API_BASE_URL=http://localhost:3001 in web/.env.local.
Sample journey: date=<tomorrow>, from=NDLS, change=CNB, to=BSB, leg1_train=90101, leg2_train=90202.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "services", "common"), os.path.join(ROOT, "services", "risk")]

ROUTES = [
    ("POST", r"^/v1/journeys/risk$", "/v1/journeys/risk", "risk"),
    ("POST", r"^/v1/journeys/explain$", "/v1/journeys/explain", "explain"),
    ("GET", r"^/v1/replays$", "/v1/replays", "risk"),
    ("GET", r"^/v1/replays/(?P<replay_id>[^/]+)$", "/v1/replays/{replay_id}", "risk"),
    ("GET", r"^/v1/corridor$", "/v1/corridor", "risk"),
    ("GET", r"^/v1/health$", "/v1/health", "risk"),
    ("POST", r"^/v1/subscriptions$", "/v1/subscriptions", "subscriptions"),
    ("GET", r"^/v1/subscriptions/(?P<sub_id>[^/]+)$", "/v1/subscriptions/{sub_id}", "subscriptions"),
    ("DELETE", r"^/v1/subscriptions/(?P<sub_id>[^/]+)$", "/v1/subscriptions/{sub_id}", "subscriptions"),
]


def create_resources() -> None:
    import boto3

    from tests.integration.conftest import TABLES

    for env, (name, _) in TABLES.items():
        os.environ[env] = name
    ddb = boto3.client("dynamodb")
    for name, keys in TABLES.values():
        ddb.create_table(TableName=name, BillingMode="PAY_PER_REQUEST",
                         AttributeDefinitions=[{"AttributeName": k, "AttributeType": t} for k, t, _ in keys],
                         KeySchema=[{"AttributeName": k, "KeyType": r} for k, _, r in keys])
    boto3.client("s3").create_bucket(Bucket="fog-mock", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    boto3.client("ssm").put_parameter(Name="/fog-mode/app-secret", Value="mock-secret-not-for-production", Type="SecureString")


def seed_real(models: str, replays: str) -> None:
    """Real model files, real timetable and the replay engine's replays (no synthetic data)."""
    from tests.integration.conftest import TABLES

    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import seed_data

    print(seed_data.seed("fog-mock", TABLES["TABLE_TIMETABLE"][0], TABLES["TABLE_LEDGER"][0], models, replays))


def seed(cap: str, fog: bool) -> None:
    import boto3

    from tests import fixtures as F
    from tests.integration.conftest import TABLES

    with boto3.resource("dynamodb").Table(TABLES["TABLE_TIMETABLE"][0]).batch_writer() as bw:
        for it in F.timetable_items():
            bw.put_item(Item=it)
    s3 = boto3.client("s3")
    m = F.manifest(version="mock-v1", cap=cap, fog=fog)
    s3.put_object(Bucket="fog-mock", Key="models/mock-v1/manifest.json", Body=json.dumps(m))
    s3.put_object(Bucket="fog-mock", Key="models/mock-v1/baseline.json", Body=json.dumps(F.baseline_model()))
    rp = os.path.join(ROOT, "tests", "data", "replay_missed_base.json")
    if os.path.exists(rp):
        doc = json.load(open(rp))
        s3.put_object(Bucket="fog-mock", Key=f"replays/{doc['replay_id']}/base.json", Body=json.dumps(doc))
        s3.put_object(Bucket="fog-mock", Key="replays/index.json", Body=json.dumps({"replays": [{
            "replay_id": doc["replay_id"], "title": doc["journey"]["title"], "window": "development",
            "outcome": "missed", "scenarios": ["base"], "chosen_at": None, "synthetic": True}]}))
    if fog:
        from tests.helpers import load_service
        from fare.timesem import now_utc
        from datetime import timedelta
        from fogcommon import corridor

        now = now_utc().replace(minute=0, second=0, microsecond=0)
        start = now.replace(hour=0)
        hours = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(96)]
        blk = {"hourly": {"time": hours, "temperature_2m": [9.0] * 96, "relative_humidity_2m": [99.0] * 96,
                          "dew_point_2m": [8.9] * 96, "wind_speed_10m": [0.5] * 96, "cloud_cover_low": [5.0] * 96,
                          "weather_code": [45] * 96}}
        load_service("forecast_ingest").run(now=now, fetch=lambda url: [blk for _ in corridor.points()], sleep=lambda s: None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=3001)
    ap.add_argument("--cap", default="band", choices=["probability", "band", "facts"])
    ap.add_argument("--fog", action="store_true", help="pretend G3 passed and seed a foggy forecast")
    ap.add_argument("--real", metavar="MODELS_DIR", help="serve real models/timetable from MODELS_DIR (e.g. "
                    "/mnt/project-files/shared/fare-data/models) and the replays in --replays")
    ap.add_argument("--model-version", default="fare-v1")
    ap.add_argument("--replays", default=os.path.join(ROOT, "web", "public", "replays"))
    a = ap.parse_args()
    os.environ.update({"AWS_DEFAULT_REGION": "ap-south-1", "AWS_REGION": "ap-south-1", "AWS_ACCESS_KEY_ID": "mock",
                       "AWS_SECRET_ACCESS_KEY": "mock", "BUCKET": "fog-mock", "MODEL_VERSION": a.model_version if a.real else "mock-v1",
                       "WEB_BASE_URL": "http://localhost:3000", "DEPLOY_COMMIT": "local-mock"})
    from moto import mock_aws

    with mock_aws():
        create_resources()
        if a.real:
            seed_real(a.real, a.replays)
        else:
            seed(a.cap, a.fog)
        from tests.helpers import load_service

        mods = {"risk": load_service("risk"), "explain": load_service("risk", "explain"), "subscriptions": load_service("subscriptions")}

        class H(BaseHTTPRequestHandler):
            def _go(self, method):
                u = urlparse(self.path)
                for m, rx, resource, mod in ROUTES:
                    mt = re.match(rx, u.path)
                    if m == method and mt:
                        n = int(self.headers.get("Content-Length") or 0)
                        ev = {"httpMethod": method, "resource": resource, "path": u.path,
                              "body": self.rfile.read(n).decode() if n else None,
                              "pathParameters": mt.groupdict() or None,
                              "queryStringParameters": {k: v[0] for k, v in parse_qs(u.query).items()} or None,
                              "headers": dict(self.headers), "isBase64Encoded": False}
                        r = mods[mod].handler(ev, None)
                        return self._send(r["statusCode"], r["headers"], r["body"])
                self._send(404, {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                           json.dumps({"error": {"code": "not_found", "message": "No such route"}}))

            def _send(self, code, headers, body):
                self.send_response(code)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self):
                self._go("GET")

            def do_POST(self):
                self._go("POST")

            def do_DELETE(self):
                self._go("DELETE")

            def do_OPTIONS(self):
                from fogcommon.http import cors_headers
                self._send(204, cors_headers(), "")

        label = f"REAL models from {a.real}, {a.model_version}" if a.real else f"SYNTHETIC data, cap={a.cap}, fog={a.fog}"
        print(f"Fog Mode mock API ({label}) on http://localhost:{a.port}")
        ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
