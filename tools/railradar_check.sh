#!/usr/bin/env bash
# Why is live running status "unavailable"? Run from a machine with AWS CLI access to the
# deployed stack. Prints the stored failure reason, then makes ONE RailRadar call with the key
# from SSM and prints only the HTTP status and error code (never the key).
#   STAGE=demo REGION=ap-south-1 TRAIN=12562 bash tools/railradar_check.sh
set -euo pipefail
STAGE=${STAGE:-demo}; REGION=${REGION:-ap-south-1}; STACK=${STACK:-fog-mode-demo}; TRAIN=${TRAIN:-12562}

LEDGER=$(aws cloudformation describe-stack-resource --region "$REGION" --stack-name "$STACK" \
  --logical-resource-id LedgerTable --query StackResourceDetail.PhysicalResourceId --output text)
echo "== Stored feed status (table $LEDGER)"
aws dynamodb get-item --region "$REGION" --table-name "$LEDGER" --key '{"pk":{"S":"feed#railradar"}}' \
  --query 'Item.{last_success_at:last_success_at.S,last_failure_at:last_failure_at.S,last_failure_reason:last_failure_reason.S,consecutive_failures:consecutive_failures.N,last_rejected_reason:last_rejected_reason.S}' --output table || true

echo "== One direct RailRadar call for train $TRAIN (key read from SSM, not printed)"
KEY=$(aws ssm get-parameter --region "$REGION" --name /fog-mode/railradar/api-key --with-decryption --query Parameter.Value --output text)
if [ -z "$KEY" ] || [ "$KEY" = "None" ]; then echo "SSM parameter /fog-mode/railradar/api-key is empty"; exit 1; fi
printf 'key length %s\n' "${#KEY}"
BODY=$(mktemp); trap 'rm -f "$BODY"' EXIT
CODE=$(curl -s -o "$BODY" -w '%{http_code}' -H "X-Api-Key: $KEY" "https://api.railradar.in/v1/trains/$TRAIN/live?haltsOnly=true")
unset KEY
echo "HTTP $CODE"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("success:", d.get("success"), "| error:", (d.get("error") or {}).get("code"), (d.get("error") or {}).get("message"), "| isLive:", (d.get("data") or {}).get("isLive"), "| lastUpdatedAt:", (d.get("data") or {}).get("lastUpdatedAt"))' "$BODY" || head -c 300 "$BODY"
cat <<'TXT'

Reading it:
  HTTP 200, success True        -> key works; redeploy with this patch, the next poller tick (15 min) records a reading.
  HTTP 401/403                  -> key wrong or not active: copy it again from the RailRadar dashboard into SSM
                                   (aws ssm put-parameter --name /fog-mode/railradar/api-key --type SecureString --overwrite --value ...)
  HTTP 429                      -> RailRadar plan limit hit; wait for the reset shown on the dashboard.
  HTTP 0 / timeout              -> network; retry later.
TXT
