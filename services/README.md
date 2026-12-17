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

## Local check against the frontend
```
python tools/mock_api.py --port 3001                       # synthetic 9xxxx trains, real handlers on moto
python tools/mock_api.py --port 3001 --real <models dir>   # real fare-v1 + timetable + engine replays
cd web && NEXT_PUBLIC_API_BASE_URL=http://localhost:3001 npx tsx scripts/smoke-api.ts
```
`scripts/smoke-api.ts` drives the frontend's own API client (zod contracts) through every route.
With `--real`, use a journey that runs within 7 days, for example
`SMOKE_DATE=<next Tue/Thu> SMOKE_FROM=PRYJ SMOKE_CHANGE=BSB SMOKE_TO=CNB SMOKE_LEG1=11061 SMOKE_LEG2=20413`.

## Deploy
Before you start:
- Bedrock: enable model access for Anthropic Claude Haiku 4.5 in ap-south-1 (console, Bedrock, Model access).
  Without it, explanations fall back to the deterministic template.
- Docker running, SAM CLI, AWS credentials for ap-south-1.

Then run one command (all inputs come from the environment; the key is stored in SSM, never in a file):
```
OPS_EMAIL=<alarm email> WEB_BASE_URL=<amplify url> RAILRADAR_API_KEY=<key> \
MODELS_DIR=<dir with baseline-v1/ and fare-v1/> ./infra/deploy.sh
```
It stores the RailRadar key and creates the app secret in SSM, builds and deploys the stack, uploads the
models, loads the timetable and the engine's replays, runs a first forecast ingest and poller tick, and
smoke-tests every route with the frontend's client. Re-run with `SKIP_BUILD=1` to reseed only.
Without local Docker, `infra/buildspec.yml` runs the same script in AWS CodeBuild (ARM, privileged).

After the deploy:
1. Confirm the OpsEmail SNS subscription (alarms and budget).
2. Set `NEXT_PUBLIC_API_BASE_URL=<ApiUrl>` in Amplify and redeploy the frontend; then redeploy the
   backend with `CORS_ORIGIN=<amplify url>`.
3. A8 alert demo: subscribe, click the SNS confirmation link, then
   `aws lambda invoke --function-name fog-mode-poller-demo --payload '{"replay_drive":{"sub_id":"<id>","replay_id":"<dev replay>","scenario":"base"}}' out.json`.
