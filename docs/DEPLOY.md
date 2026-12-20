# Deploying Fog Mode (backend on AWS + frontend on Amplify)

This guide starts from an empty AWS account and ends with the live site. Expect about an hour, most of it
waiting for builds. Every command runs from the repository root unless stated otherwise.

**Golden rule: no secret ever goes into the repo, a commit, a screenshot or a chat.** The RailRadar key and the
app secret live only in AWS SSM Parameter Store. AWS access keys live only in your local `~/.aws/` folder.

## What you will end up with

| Piece | Where | Made by |
|---|---|---|
| API (risk, explain, subscriptions, replays, corridor, health) | API Gateway + Lambda, `ap-south-1` | `infra/deploy.sh` (SAM) |
| Live poller (every 15 min), forecast ingest (every 3 h), maintenance (hourly) | EventBridge + Lambda | same |
| Data | DynamoDB (6 tables), S3 bucket (models, replays) | same |
| Alerts | One SNS topic per subscription, email | same |
| Plain-language explanations | Bedrock, Claude Haiku 4.5 (template fallback if Bedrock is off) | same |
| Alarms, dashboard, $20 budget | CloudWatch + AWS Budgets, emails to `OPS_EMAIL` | same |
| Website | AWS Amplify Hosting, built from `web/` via `amplify.yml` | Amplify console |

## 0. What you need before you start

- [ ] An AWS account you can sign in to as an admin. Keep the region set to **Asia Pacific (Mumbai) `ap-south-1`**
      in the top-right corner of the console for every step.
- [ ] The model files: `fog-mode-models.zip`, shared by Anshu. They are not in git. Unzip it anywhere; you get
      `models/baseline-v1/` and `models/fare-v1/`.
- [ ] The alarm email address. Alarm and budget emails go here.
- [ ] (Optional) The RailRadar API key. **Without it the site still works:** live delays show as
      "unavailable" and the app falls back to timetable and forecast evidence. Add it later in step 3.
- [ ] A way to build container images. Pick one:
  - **Path A, your laptop:** Docker Desktop running, plus AWS CLI v2, SAM CLI, Python 3.12+, Node 20+, `make`, `git`.
  - **Path B, no Docker:** AWS CodeBuild runs everything in the cloud (step 5B). You only need a browser and the AWS CLI.

## 1. AWS access (CLI credentials)

For a hackathon account, the quickest safe route is an IAM user just for this deploy:

1. Console → **IAM** → Users → **Create user** → name `fog-mode-deployer`.
2. Permissions: **Attach policies directly** → `AdministratorAccess`. This is a demo account; delete the user after
   the hackathon.
3. Open the user → **Security credentials** → **Create access key** → "Command Line Interface (CLI)".
4. On your machine:
   ```bash
   aws configure --profile fogmode
   # Access key / Secret key: paste them here only
   # Default region: ap-south-1
   # Output: json
   export AWS_PROFILE=fogmode
   aws sts get-caller-identity          # must print your account number
   ```
If your team uses IAM Identity Center (SSO), `aws configure sso` works just as well. Never paste the keys into
the repo, a `.env` file that gets committed, or chat.

## 2. Turn on Bedrock for Claude Haiku 4.5

Bedrock models are enabled by default now, but **Anthropic models need a one-time "first time use" form** per
account before the first call.

1. Console → **Amazon Bedrock** (region `ap-south-1`) → **Model catalog** → search **Claude Haiku 4.5**.
2. Open it. If you see a prompt to submit use-case details, fill in the short form (company: your team name,
   use case: "hackathon demo: plain-language explanation of train connection risk"). Approval is usually instant.
3. Test it in **Playgrounds → Chat**: pick Claude Haiku 4.5 and send "hello". If you get an answer, Bedrock is ready.

The app calls the **global** inference profile `global.anthropic.claude-haiku-4-5-20251001-v1:0`, which is
supported from Mumbai. To keep processing inside India instead, deploy with
`BEDROCK_MODEL_ID=in.anthropic.claude-haiku-4-5-20251001-v1:0` (see the variables table below).

If Bedrock is not ready, deploy anyway: explanations then come from the deterministic template, which states
the same facts and numbers.

## 3. Store the RailRadar key (optional, can be done any time)

`infra/deploy.sh` stores it for you if you pass `RAILRADAR_API_KEY`. To do it by hand instead (for example later,
once the key arrives):
```bash
read -s RR && aws ssm put-parameter --region ap-south-1 --type SecureString --overwrite \
  --name /fog-mode/railradar/api-key --value "$RR" && unset RR
```
`read -s` keeps the key out of your shell history. The poller picks it up on its next 15-minute tick; no redeploy
is needed. `/v1/health` then shows `railradar.status` changing from `not_configured`.

The app secret (`/fog-mode/app-secret`, used to hash emails and sign unsubscribe links) is created automatically
by the deploy script with a random value. Never change it after people subscribe, or their unsubscribe links break.

## 4. Get the code

```bash
git clone https://github.com/abhinav0singh/itinerary.git
cd itinerary
```

## 5A. Deploy the backend from your laptop (Docker)

```bash
pip install aws-sam-cli cfn-lint boto3        # if not installed
(cd web && npm ci)                             # lets the script run the frontend smoke test

OPS_EMAIL='<alarm email>' \
MODELS_DIR=/path/to/unzipped/models \
RAILRADAR_API_KEY='<key, or leave this line out>' \
./infra/deploy.sh
```

What it does, in order:
1. Prints the account and region it is about to use. **Stop with Ctrl-C if it is the wrong account.**
2. Stores the RailRadar key (if given) and creates the app secret in SSM.
3. Lints and builds (`sam build --use-container`; the risk, explain and poller functions are an arm64 container
   image with LightGBM), then deploys the `fog-mode-demo` stack. The first deploy takes 10–20 minutes.
4. Uploads the models, loads the timetable (564 trains) into DynamoDB and the six engine replays into S3.
5. Runs one forecast ingest and one poller tick.
6. Smoke-tests every API route with the frontend's own client and prints `NEXT_PUBLIC_API_BASE_URL=...`.
   Copy that URL; you need it in step 6.

All variables:

| Variable | Default | Meaning |
|---|---|---|
| `OPS_EMAIL` | none | Alarm + budget email. Strongly recommended. |
| `MODELS_DIR` | none | Folder holding `baseline-v1/` and `fare-v1/`. Uploaded to `s3://<bucket>/models/`. |
| `RAILRADAR_API_KEY` | none | Stored in SSM. Omit to deploy without live data. |
| `MODEL_VERSION` | `fare-v1` | Which model the API serves. `baseline-v1` is the fallback. |
| `WEB_BASE_URL` | `http://localhost:3000` | The Amplify URL; used in alert emails and unsubscribe links. Set in step 7. |
| `CORS_ORIGIN` | `*` | Lock to the Amplify URL in step 7. |
| `BEDROCK_MODEL_ID` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | Bedrock inference profile; `in.` prefix keeps processing in India. |
| `STACK` | `fog-mode-demo` | CloudFormation stack name. |
| `SKIP_BUILD=1` | off | Skip build/deploy; only reseed data and smoke-test. |

## 5B. Deploy the backend without Docker (AWS CodeBuild)

1. Upload nothing yet. Console → **CodeBuild** (`ap-south-1`) → **Create build project**:
   - Name `fog-mode-deploy`.
   - Source: **Public repository** → `https://github.com/abhinav0singh/itinerary.git`, branch `main`.
   - Environment: Managed image → **Amazon Linux** → **ARM** (`aws/codebuild/amazonlinux-aarch64-standard:3.0`),
     **Privileged** ticked (needed for Docker), compute 8 GB.
   - Service role: new role. After creating the project, open that role in IAM and attach `AdministratorAccess`
     (demo account only).
   - Buildspec: **Use a buildspec file** → name `infra/buildspec.yml`.
   - Environment variables (plain text): `OPS_EMAIL` = alarm email. Do **not** put the RailRadar key here; store it
     with step 3 instead.
2. **Start build.** The first run creates the stack; the log ends with a warning that the models are missing.
3. Upload the models into the new bucket (its name is in CloudFormation → `fog-mode-demo` → Outputs →
   `DataBucketName`):
   ```bash
   aws s3 sync /path/to/unzipped/models s3://<DataBucketName>/models/
   ```
   (or use the S3 console: open the bucket, create folder `models`, upload both folders.)
4. **Start build** again with an extra environment variable `SKIP_BUILD` = `1`. This loads the timetable and the
   replays, runs the first ingest and poller tick, and smoke-tests the API. The `ApiUrl` output is your API base URL.

If the build fails at `runtime-versions`, edit `infra/buildspec.yml` to the Python and Node versions the image
lists in the error and start again.

## 5C. Changing settings later

Run `./infra/deploy.sh` again with **all** the variables you want (for example `OPS_EMAIL`, `WEB_BASE_URL`,
`CORS_ORIGIN`, `BEDROCK_MODEL_ID`). Anything you leave out goes back to its default, so keep the full command
in a private note (without the RailRadar key, which is already stored in SSM).

## 6. Deploy the website on Amplify

1. Console → **AWS Amplify** → **Create new app** → **GitHub** → authorise → repo `abhinav0singh/itinerary`,
   branch `main`.
2. Tick **My app is a monorepo** and set the root directory to `web`. Amplify detects Next.js and uses the
   repo's `amplify.yml`.
3. **Advanced settings → Environment variables:**
   - `NEXT_PUBLIC_API_BASE_URL` = the `ApiUrl` from step 5 (no trailing slash), e.g.
     `https://abc123.execute-api.ap-south-1.amazonaws.com/demo`
4. **Save and deploy.** The build runs the frontend tests, then `next build`. When it finishes, open the
   `https://main.<id>.amplifyapp.com` URL. The header badge must say **Connected to API** (not "Demo data").

## 7. Point the backend at the website

Now that the Amplify URL is known, redeploy so alert emails link to the site and CORS is locked to it:
```bash
OPS_EMAIL='<alarm email>' WEB_BASE_URL=https://main.<id>.amplifyapp.com \
CORS_ORIGIN=https://main.<id>.amplifyapp.com ./infra/deploy.sh
```
(CodeBuild: add `WEB_BASE_URL` and `CORS_ORIGIN` as environment variables, remove `SKIP_BUILD`, start build.)

## 8. Confirm the emails

- AWS sends **"AWS Notification - Subscription Confirmation"** to `OPS_EMAIL` for the alarm topic. Click
  **Confirm subscription**, otherwise alarms are silent.
- The budget (`fog-mode-demo`, $20/month) emails at 50%, 100% and forecast-100%.

## 9. Smoke checks (do all of them before recording the demo)

```bash
API=<ApiUrl>
curl -s $API/v1/health | python3 -m json.tool      # status ok/degraded, model_loaded true, model_version fare-v1
curl -s $API/v1/replays | python3 -m json.tool     # 6 replays
cd web && NEXT_PUBLIC_API_BASE_URL=$API npx tsx scripts/smoke-api.ts
```
`health.status` is `degraded` (not `down`) while RailRadar is not configured or the first forecast has not landed.
That is expected.

In the browser:
1. **Plan** a journey that runs within the next 7 days. Known-good pair: **Prayagraj Jn (PRYJ) → Varanasi Jn
   (BSB) → Kanpur Central (CNB)**, trains **11061** then **20413** (20413 runs Tuesdays and Thursdays).
   The result shows "Facts only" far ahead and moves up the evidence ladder (band, then probability) as the day
   gets closer and live reports arrive.
2. Switch **EN / हि** and open the explanation: Hindi text appears.
3. **Replay**: pick each replay, play it, try the slow/patchy/degraded scenarios.
4. **Watch this journey** with your own email: you get an AWS SNS confirmation email; after confirming,
   **Monitor** shows the journey as watching. Unsubscribe from the link in the email or the Monitor page.
5. Alert demo on a replay (sends real alert emails to the subscribed address):
   ```bash
   aws lambda invoke --function-name fog-mode-poller-demo --cli-binary-format raw-in-base64-out \
     --payload '{"replay_drive":{"sub_id":"<sub id from Monitor>","replay_id":"<replay_id>","scenario":"base"}}' out.json
   ```
   Take `<replay_id>` from `curl -s $API/v1/replays`, choosing one whose `outcome` is `missed` (it raises alerts).
   Only development-window replays are accepted.
6. CloudWatch → **Dashboards → fog-mode-demo**: poller ticks, RailRadar quota, explain source (bedrock vs template).

## 10. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `deploy.sh` prints the wrong account | `export AWS_PROFILE=fogmode` (or the right profile) and run again. |
| `Cannot connect to the Docker daemon` | Start Docker Desktop, or use path 5B. |
| `sam build` fails on `lightgbm`/`libgomp` | The image must build for arm64: on an Intel/AMD laptop enable "Use Rosetta/QEMU" in Docker Desktop, or use 5B (ARM build host). |
| Stack in `ROLLBACK_COMPLETE` | CloudFormation → delete the stack, read the first red event for the reason, fix, rerun. |
| `ConcurrentExecutions` / reserved concurrency error | New accounts have a low Lambda quota; keep `ReservedConcurrency=0` (the default). |
| `/v1/health` says `model_loaded: false` | Models not in `s3://<bucket>/models/fare-v1/`. Upload them, then `SKIP_BUILD=1 ./infra/deploy.sh`. |
| Risk returns `no_connection` | The second train doesn't run on that date or leaves before the first arrives. Try another date (see step 9). |
| Risk returns `invalid_date` | Dates must be today to 7 days ahead (IST). |
| Explanations never say "bedrock" on the dashboard | Bedrock form not submitted (step 2) or the model ID is wrong. The template fallback keeps the site working meanwhile. Check the `fog-mode-explain-demo` logs for `AccessDeniedException`. |
| Site says "Demo data" instead of "Connected to API" | `NEXT_PUBLIC_API_BASE_URL` missing in Amplify; add it and **redeploy** (it is baked in at build time). |
| Browser console shows CORS errors | `CORS_ORIGIN` doesn't exactly match the site URL (scheme, no trailing slash). Redeploy with the right value, or `*`. |
| No subscription confirmation email | Check spam; SNS sends from `no-reply@sns.amazonaws.com`. |
| RailRadar is `failing` or `unavailable` | Check `feeds.railradar.last_failure_reason`, `last_failure_at`, quota and sanitized poller logs. A 401 indicates the provider did not accept the credential sent; a 429 indicates a provider limit. A rejected train lookup is not an authentication failure. |
| Budget alarm emails | Costs are tiny at demo traffic; the biggest item is Bedrock calls. Check Cost Explorer. |

## 11. After the hackathon (clean-up)

```bash
aws cloudformation delete-stack --stack-name fog-mode-demo --region ap-south-1
```
Then empty and delete the data bucket if it remains (it is versioned), delete the Amplify app, the two SSM
parameters, the CodeBuild project, and the `fog-mode-deployer` IAM user.
