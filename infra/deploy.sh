#!/usr/bin/env bash
# One-command deploy of the Fog Mode backend to ap-south-1.
#
#   OPS_EMAIL=you@example.com WEB_BASE_URL=https://main.xxxx.amplifyapp.com \
#   RAILRADAR_API_KEY=... ./infra/deploy.sh
#
# Needs: AWS credentials (env or profile), Docker, SAM CLI, Python 3.12+, Node 20+.
# Every input comes from the environment; nothing secret is written to the repo or printed.
#   OPS_EMAIL          alarm + budget email (optional but recommended)
#   WEB_BASE_URL       frontend URL used in alert emails / unsubscribe links (optional)
#   CORS_ORIGIN        default '*'; set to the Amplify URL once it is known
#   RAILRADAR_API_KEY  stored as SSM SecureString /fog-mode/railradar/api-key (only if set)
#   MODEL_VERSION      default fare-v1 (falls back to whatever is in s3 models/)
#   MODELS_DIR         local model directory to upload (baseline-v1/, fare-v1/); optional
#   BEDROCK_MODEL_ID   default global Claude Haiku 4.5 inference profile
#   STACK              default fog-mode-demo
#   SKIP_BUILD=1       seed + smoke test only
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION=${AWS_REGION:-ap-south-1} AWS_DEFAULT_REGION=${AWS_REGION:-ap-south-1}
STACK=${STACK:-fog-mode-demo}
MODEL_VERSION=${MODEL_VERSION:-fare-v1}
COMMIT=$(git rev-parse --short HEAD 2>/dev/null || echo dev)

echo "== account: $(aws sts get-caller-identity --query Account --output text), region $AWS_REGION, stack $STACK"

if [[ -n "${RAILRADAR_API_KEY:-}" ]]; then
  aws ssm put-parameter --name /fog-mode/railradar/api-key --type SecureString --overwrite \
    --value "$RAILRADAR_API_KEY" >/dev/null && echo "== RailRadar key stored in SSM"
fi
if ! aws ssm get-parameter --name /fog-mode/app-secret >/dev/null 2>&1; then
  aws ssm put-parameter --name /fog-mode/app-secret --type SecureString \
    --value "$(python3 -c 'import secrets;print(secrets.token_hex(32))')" >/dev/null && echo "== app secret created"
fi

if [[ "${SKIP_BUILD:-}" != 1 ]]; then
  make -C infra layer lint
  sam build --use-container --template-file infra/template.yaml --build-dir .aws-sam/build
  PARAMS=("DeployCommit=$COMMIT" "ModelVersion=$MODEL_VERSION" "CorsOrigin=${CORS_ORIGIN:-*}")
  [[ -n "${OPS_EMAIL:-}" ]] && PARAMS+=("OpsEmail=$OPS_EMAIL")
  [[ -n "${WEB_BASE_URL:-}" ]] && PARAMS+=("WebBaseUrl=$WEB_BASE_URL")
  [[ -n "${BEDROCK_MODEL_ID:-}" ]] && PARAMS+=("BedrockModelId=$BEDROCK_MODEL_ID")
  sam deploy --template-file .aws-sam/build/template.yaml --config-file "$PWD/infra/samconfig.toml" \
    --stack-name "$STACK" --no-confirm-changeset --parameter-overrides "${PARAMS[@]}"
fi

out() { aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API=$(out ApiUrl); BUCKET=$(out DataBucketName); TT=$(out TimetableTableName); LEDGER=$(out LedgerTableName)
POLLER=$(out PollerFunctionName); INGEST=$(out ForecastIngestFunctionName)

# Model files are not in git: upload from MODELS_DIR if given, then use whatever is in S3.
TMP=$(mktemp -d)
if [[ -n "${MODELS_DIR:-}" ]]; then aws s3 sync "$MODELS_DIR" "s3://$BUCKET/models/" --exclude '*.DS_Store'; fi
SEED=(--bucket "$BUCKET" --timetable-table "$TT" --ledger-table "$LEDGER" --replays web/public/replays)
if aws s3 cp "s3://$BUCKET/models/$MODEL_VERSION/timetable.json" "$TMP/timetable.json" >/dev/null 2>&1; then
  SEED+=(--timetable "$TMP/timetable.json")
else
  echo "!! s3://$BUCKET/models/$MODEL_VERSION/ is missing; risk returns model_unavailable until it is uploaded"
fi
python3 tools/seed_data.py "${SEED[@]}"

echo "== first forecast ingest and poller tick"
aws lambda invoke --function-name "$INGEST" --payload '{}' --cli-binary-format raw-in-base64-out "$TMP/ingest.json" >/dev/null; cat "$TMP/ingest.json"; echo
aws lambda invoke --function-name "$POLLER" --payload '{}' --cli-binary-format raw-in-base64-out "$TMP/poll.json" >/dev/null; cat "$TMP/poll.json"; echo

echo "== smoke test against $API"
curl -fsS "$API/v1/health"; echo
if [[ -d web/node_modules ]]; then (cd web && NEXT_PUBLIC_API_BASE_URL="$API" npx -y tsx scripts/smoke-api.ts); fi
echo "== done. NEXT_PUBLIC_API_BASE_URL=$API"
