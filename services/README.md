# Fog Mode backend (services/ and infra/)

Serverless backend for FARE in **ap-south-1**. No passenger request calls an external
service: the API reads versioned model files (S3) and DynamoDB caches; two EventBridge
schedules keep the caches fresh.

| AWS service | What it does here |
|---|---|
| API Gateway (REST, stage `demo`) | 8 routes, throttled 5 req/s burst 10, X-Ray tracing |
| Lambda ×5 (Python 3.12, arm64) | risk, explain and poller run one container image (ECR) with LightGBM for the FARE engine; subscriptions and forecast-ingest are zip functions on a shared layer |
| DynamoDB ×6 (on-demand) | live_status, forecast_cache, tracked_trains, subscriptions, timetable, ledger (quota/alerts/feeds) |
| EventBridge ×3 | poll every 15 min, forecast every 3 h, cleanup hourly |
| SNS | one topic per email subscription (A6) + ops alarm topic |
| S3 | `models/<version>/`, `replays/`, `raw/` (30-day lifecycle) |
| Bedrock | Claude Haiku via global cross-Region inference rewords answers (en/hi), number-checked, template fallback |
| SSM Parameter Store | RailRadar key + app secret (SecureString, never in the repo) |
| CloudWatch | EMF metrics, 5 alarms, dashboard `fog-mode-demo` |
| AWS Budgets | $20/month with alerts at $10 and $20 |

## Layout
- `fare/alerts.py`, `fare/evidence.py`, `fare/timesem.py`, `fare/ladder.py`, `fare/serving_api.py` — pure modules shared with replay (`fare/polling.py`, `fare/replay_view.py` come from the replay track).
- `services/common/fogcommon/` — quota guard (A4), RailRadar client, live store, forecast cache (A7), timetable + journey validation (A7), engine loader + A8 baseline engine, risk core, subscriptions/SNS (A6), email texts.
- `services/{risk,subscriptions,poller,forecast_ingest}/` — Lambda handlers.
- `api/openapi.yaml` — the contract; `api/examples/` — responses produced by the real handlers on synthetic data.
- `infra/template.yaml` — SAM stack; `infra/Makefile` builds the layer.
- `tools/mock_api.py` — local API on :3001 (moto + synthetic fixtures) for frontend work.
- `tools/load_timetable.py` — loads the data pipeline's `timetable.json`.

## Test
```
pip install -r requirements-dev.txt
pytest            # unit + moto integration + contract tests
```

## Deploy (after the AWS account is ready)
1. One-time secrets (never in a file):
   ```
   aws ssm put-parameter --region ap-south-1 --type SecureString --name /fog-mode/railradar/api-key --value '<key>'
   aws ssm put-parameter --region ap-south-1 --type SecureString --name /fog-mode/app-secret --value "$(openssl rand -hex 32)"
   ```
2. Bedrock: in the console, enable model access for Anthropic Claude Haiku 4.5 (ap-south-1).
3. Docker must be running (SAM builds the serving image). `make -C infra deploy PARAMS="OpsEmail=<you> WebBaseUrl=<amplify url> RailRadarPlan=free"`
   (add `ReservedConcurrency=5` only if the account's concurrency quota is above 50).
4. Upload the model: `aws s3 cp models/baseline-v1/ s3://<DataBucketName>/models/baseline-v1/ --recursive`
   (manifest.json + baseline.json, format in `services/common/fogcommon/engine.py`).
5. Load the timetable: `python tools/load_timetable.py timetable.json --table <TimetableTableName> --ledger <LedgerTableName>`.
6. Upload replays: `aws s3 sync replays/ s3://<DataBucketName>/replays/`.
7. Confirm the OpsEmail SNS subscription; check `GET <ApiUrl>/v1/health`.
8. A8 alert demo: subscribe, click the SNS confirmation link, wait one tick (or invoke the poller), then
   `aws lambda invoke --function-name fog-mode-poller-demo --payload '{"replay_drive":{"sub_id":"<id>","replay_id":"<dev replay>","scenario":"base"}}' out.json`.

The FARE code (fare/serving.py and its modules) and data/corridor.yaml must be in the repo before the image is built.
Switching to FARE after the freeze: upload `models/fare-v1/` and redeploy with `ModelVersion=fare-v1`.
