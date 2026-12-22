# Fog Mode

**Will I make my connecting train tonight?** Fog Mode is a winter connection-risk app for two-train
journeys on the Delhi – Kanpur – Prayagraj – Varanasi – Patna rail corridor. Its engine, **FARE**
(Fog-Aware Reliability Engine), watches both trains, estimates how much of your change time is left,
and can email you when the evidence points to a missed connection.

> **Live demo:** <!-- LIVE_URL --><https://main.de0ypprt8hses.amplifyapp.com><!-- /LIVE_URL -->
> (AWS Amplify Hosting; API on API Gateway + Lambda in `ap-south-1`). The screenshots below come
> from the deployed API: the Plan, Compare, Replay, Results and Business shots from the live site
> on 18 Dec 2026; the Journey shot from a production build on 20 Dec 2026, pointed at the same
> API. The landing shots show the pixel-train hero.

**What the model can tell you today.** On development data, FARE beats the strongest baseline for same-day connections. The app shows a risk band that day and journey facts further out. None of the evaluated horizons qualified for a passenger-facing percentage. In baseline replays, some alerts arrived hours ahead, but more than half of missed connections lacked a timely warning. See [evaluation and gates](#evaluation-and-gates) for the measurements.

![Fog Mode landing page](docs/screenshots/landing.jpg)

Built for the AWS x WeMakeDevs Winter Hacks (17–20 Dec 2026).

---

## 1. Problem

Every winter, dense fog across the Indo-Gangetic plain slows trains on the Delhi–Patna corridor by
hours. Passengers who need two trains (say New Delhi → Kanpur, then Kanpur → Varanasi) book a
change with a planned buffer, but on a fog night the first train eats that buffer and the second
train leaves without them. Today they find out on the platform, often at 2 a.m., with no
alternative planned.

<!-- gen:problem -->
In our corridor data, **10,551 train pairs** can be joined at 5 change stations. Across the development data (leg-2 dates 8 Feb 2025 to 15 Jan 2026), **15,056 of 109,487 labelled pair-days (13.8%)** missed the 30-minute change; on pairs where both trains' times are recorded exactly it was **3,363 of 15,000 (22.4%)**.
<!-- /gen:problem -->

Existing tools show one train's running status. None of them answer the passenger's real question:
*given how late train 1 is now, and what fog is coming, will I still catch train 2?*

## 2. Value proposition

- **One answer about the connection, not two train statuses.** Minutes planned, minutes needed and
  minutes likely left at the change, instead of two delay numbers to subtract in your head.
- **Early warning.** An email when the risk changes, ideally hours before the change, so there is
  still time to pick a later train or rebook.
- **Honest about what it knows.** FARE shows a calibrated probability only where it was proven on
  held-out data. Otherwise it shows a Low/Medium/High band, and otherwise only the facts. It never
  invents a number.
- **Alternatives ready.** Later trains from your change station, ranked by how much margin they give.
- **Hindi and English.** One switch, kept on the device.
- **Cheap and serverless.** Runs on AWS in `ap-south-1` under a $20/month budget alarm, with no
  passenger request ever calling an outside service directly.

## 3. Approach

### 3.1 Data
- **Train running history:** Hugging Face `pjay-in/indian-railways-delays` (Kaggle and NTES
  configs) turned into one `stop_events` table with strict checks (duplicate keys, impossible
  delays, time running backwards). Corridor stations: NDLS, CNB, LKO, LJN, PRYJ, BSB, DDU, PNBE.
- **Journey population:** every train pair that changes at CNB, LKO, LJN, PRYJ or BSB and keeps
  direction, frozen once in `eval/population.parquet` with its hash in `eval/population.sha256`.
  It is never extended.
- **Weather:** NOAA GHCNh station observations (fog codes, visibility) and Open-Meteo archived
  forecasts for the corridor cities.
- **Live status (production):** RailRadar, polled on a quota-aware schedule.
- **Weather forecast (production):** Open-Meteo, fetched by the forecast-ingest function and
  served only from a complete refresh.

<!-- gen:data -->
| Item | Value |
|---|---|
| Stop events kept after checks | 1,106,928 |
| Train runs kept | 50,471 |
| Runs dropped by checks | 258 |
| Trains calling on the corridor | 609 |
| Frozen journey pairs | 10,551 |
| …with exact labels | 811 |
| …with approximate labels | 9,740 |

Pairs by change station: CNB 3,876, PRYJ 3,052, BSB 2,236, LKO 1,383, LJN 4.

Sources: `reports/stop_events_checks.json`, `reports/population_summary.json`.
<!-- /gen:data -->

### 3.2 Model (FARE)
- **Baselines first.** B0 (historical miss rate of the pair), B1/B1L (logistic on the last-7-run
  median delays), B2 (schedule slack only). Every FARE claim is measured against the best of them.
- **Delay model per horizon.** LightGBM predicts each train's delay at the change station as a
  *deviation from its last-7-run median or its latest live delay*, because trees cannot extrapolate
  to fog levels they have not seen. Three horizons, trained at 96 h (**H3**), 36 h (**H1**) and 6 h (**H0**)
  before leg 2's departure; live positions are used only within 12 h of the change (H0).
- **Point-in-time features only.** Each feature uses data available before its prediction time:
  history before the run, corridor and station "stress" over the past 24 h, calendar, stop order.
  A guard (`fare.guard.require_freeze()`) blocks code that reads final-test outcomes until the
  `eval-freeze` tag exists.
- **Miss probability by paired simulation.** The two trains' residual errors are correlated (E6),
  so FARE draws them in pairs from a residual pool and counts how often leg 1 arrives later than
  leg 2's departure minus the minimum connection time (30 min).
- **Calibration** (none / Platt / isotonic, chosen by cross-validated log-loss), then the
  **evidence ladder**: probability → band → facts, decided by gates G4 and G5 per horizon.
- **Fog proxy.** A four-input fog-night score (dew-point spread, humidity, wind, fog codes) drawn
  from forecasts. The ablation below showed no accuracy gain in the delay models, so fog is shown
  to the user as context and is not a model input.

### 3.3 Replay engine (alerts without historical live data)
There is no archive of what a live feed showed at 2 a.m. last January, so the replay engine
rebuilds it. It walks a real past journey every 15 minutes through a simulated provider feed
(report latency, missing reports, four feed-quality scenarios: normal, slow, patchy, degraded),
runs the same polling planner and alert state machine as production, and joins the truth only
after the last tick. Tests assert that nothing after the tick time ever reaches the model.
Details: [`docs/replay_engine.md`](docs/replay_engine.md).

### 3.4 Explanations with Amazon Bedrock
Claude Haiku 4.5 on Bedrock rewrites the structured risk answer in plain English or Hindi. Every
number in the generated text is checked against the facts; if one doesn't match, or Bedrock is
unavailable, a template answer is used instead.

## 4. Features

| | |
|---|---|
| **Plan** — enter both trains and the change station; the form checks direction, running days, the 7-day window and minimum connection time as you type. | ![Planner](docs/screenshots/plan.png) |
| **Journey** — the connection outlook (probability, band or facts), time left to change, both trains on a real map, delay ranges, fog context, explanation, and "Watch this journey". | ![Journey](docs/screenshots/journey.png) Live API, same day (20 Dec): a risk band, with each train's delay marked as predicted. The banner says live running data is unavailable because no RailRadar reading had arrived yet. |
| **Compare** — later trains from the change station, ranked by supported risk; your original journey stays saved. | ![Compare](docs/screenshots/compare.png) |
| **Replay Lab** — replay real past fog nights from the development window: both trains move along the line, the risk timeline builds up tick by tick, and the email alert log shows exactly when the app would have warned you. Switch feed quality between Normal, Slow, Patchy and Poor. | ![Replay Lab](docs/screenshots/replay.png) |
| **Results** — measured model results from the evaluation report; until the frozen test is scored, the development-data results, labelled "Not the final test". Fixture numbers are never shown as results. | ![Results](docs/screenshots/intelligence.png) |
| **For business** — a labelled concept for travel vendors and the developer API examples. | ![Business](docs/screenshots/business.png) |

Also: email alerts through SNS (subscribe, confirm, unsubscribe link, no email kept in the
browser), **My journeys** on the device, a Hindi / English switch, a state inspector to show
loading, empty, error, stale and offline states, and a mobile layout.

<p align="center"><img src="docs/screenshots/landing-mobile.jpg" alt="Mobile landing" width="300"></p>

### 4.1 Where each value on screen comes from

Every operational value is one of: **live** (an upstream reading, with its age), **scheduled**
(the timetable), **predicted** (FARE, labelled "likely"), **historical** (recorded runs, only in
Replay) or **unavailable** (said in words, never filled in).

| What you see | Kind | Upstream source | Refresh | When it fails |
|---|---|---|---|---|
| Stations, trains, stops, running days | Scheduled reference | NTES timetable snapshot loaded into DynamoDB (`GET /v1/corridor`, version shown in the app) | On timetable reload | Planner can't validate; error shown |
| Train running status, live delay, last station | Live | RailRadar via the poller Lambda; key in SSM, never in the browser | Poller every 15 min (`fare.polling` picks the trains that are due), plus quota-guarded on-demand lookups | Banner says live data is unavailable or stale, with the last reading's real age or "no reading yet"; same-day results drop to the day-ahead model and no escalating alerts are sent |
| Delay ranges, risk band or probability | Predicted | FARE model from S3, run by the risk Lambda on each request | Per request | Evidence ladder caps the output (facts only when the model or data don't support more); model failure shows an error, never a guess |
| Fog risk | Predicted (proxy) | Open-Meteo forecast (humidity, dew point, wind), through the fog proxy | Forecast ingest every 3 h; only complete refreshes are served | Hidden when the forecast is stale, has no matching lead time, or gate G3 has not passed |
| Alternatives | Scheduled + predicted | Timetable, ranked by the same model | Per request | Empty list said in words; seat availability is never claimed |
| Explanation text | Derived | Amazon Bedrock rewrite of the response fields, or a deterministic template | Per request | Deterministic template from the same fields; only Bedrock text carries the Bedrock note |
| Email alerts | Live + predicted | Poller → `fare.alerts` state machine → SNS | Every poller tick | No alert on stale data; replay-driven demo emails are tagged `[Replay demo]` |
| Replay Lab | Historical | Recorded development-window runs (`replays/` in S3) | Static | Labelled as a replay of a past night |
| Results page | Evaluation | `eval/report.json` from the frozen test | After the final test | "No score yet" |
| Service status | Live | `GET /v1/health` (feeds, quota, model) | Every 60 s | "Can't reach the service health check" |
| Landing delay dial | Illustration | None: a slider | n/a | Captioned "Sample delay · not a live prediction" |
| For business: vendor concept | Illustration | Synthetic, watermarked | n/a | `NEXT_PUBLIC_FEATURE_VENDOR_DEMO=off` hides it |

**Demo mode is opt-in.** Synthetic fixtures run only with `NEXT_PUBLIC_DEMO_MODE=on`, or in a
local dev/test build with no API set. A production build without an API URL shows "Not connected"
and empty states. A failing API is shown as an error; it never switches to fixtures.

## 5. Architecture

- **Check a connection.** The web app sends the journey to API Gateway. The risk function reads the model from S3 and train data from DynamoDB. A separate explanation function can ask Bedrock to put the result into English or Hindi.
- **Watch a journey.** EventBridge runs the poller after the passenger closes the app. The poller checks fresh evidence against the alert rules and uses SNS to email confirmed subscribers.
- **Replay a past journey.** The replay engine reconstructs the feed one observation at a time and applies the same alert rules. Replay Lab shows when a warning would have fired under the selected feed conditions.

```mermaid
flowchart LR
  user([Passenger<br/>browser / phone])
  mail([Passenger inbox])

  subgraph AWS["AWS · ap-south-1"]
    amp["AWS Amplify Hosting<br/>Next.js web app"]
    apigw["API Gateway (REST)<br/>throttled, X-Ray"]

    subgraph compute["AWS Lambda"]
      risk["risk + explain<br/>(container image, LightGBM)"]
      subs["subscriptions"]
      poller["poller<br/>(container image)"]
      fc["forecast-ingest"]
    end

    subgraph store["Data"]
      ddb[("DynamoDB ×6<br/>live_status · forecast_cache<br/>tracked_trains · subscriptions<br/>timetable · ledger")]
      s3[("S3<br/>models/ · replays/ · raw/")]
      ssm[("SSM Parameter Store<br/>RailRadar key, app secret")]
    end

    eb["EventBridge<br/>poll 15 min · forecast 3 h · cleanup 1 h"]
    sns["Amazon SNS<br/>per-subscription topics + ops"]
    bedrock["Amazon Bedrock<br/>Claude Haiku 4.5"]
    cw["CloudWatch<br/>metrics · 5 alarms · dashboard"]
    budget["AWS Budgets<br/>$20 / month"]
    ecr["Amazon ECR<br/>serving image"]
  end

  rr[(RailRadar<br/>live running status)]
  om[(Open-Meteo<br/>forecasts)]

  user --> amp
  amp -->|HTTPS JSON| apigw
  apigw --> risk
  apigw --> subs
  risk --> ddb
  risk --> s3
  risk -->|reword en/hi, number-checked| bedrock
  subs --> ddb
  subs --> sns
  eb --> poller
  eb --> fc
  poller -->|quota guard A4| rr
  poller --> ddb
  poller -->|alert state machine| sns
  fc --> om
  fc --> ddb
  poller --> ssm
  sns --> mail
  ecr -.-> risk
  ecr -.-> poller
  compute -.-> cw
  cw --> sns
```

Key design choices:

- **No passenger request calls an outside service.** `risk` reads only DynamoDB caches and the
  versioned model in S3. Only the scheduled poller and forecast-ingest functions talk to RailRadar
  and Open-Meteo, under a daily and monthly quota guard (`services/common/fogcommon/quota.py`).
- **Model files are versioned in S3** (`models/<version>/manifest.json`). The deployment script defaults to `fare-v1`. Upload the matching model bundle so the risk function can load it.
- **Alerts are a state machine** (`fare/alerts.py`), shared by production and the replay engine,
  with an evidence key so a re-fetched but unchanged forecast never triggers a second email.
- **Secrets live in SSM** as SecureStrings; the browser only ever sees the API base URL.

| AWS service | Role |
|---|---|
| Amplify Hosting | Builds and serves `web/` (`amplify.yml`) |
| API Gateway | 8 routes, stage `demo`, 5 req/s with burst 10, X-Ray |
| Lambda (Python 3.12, arm64) | risk, explain, poller (one ECR image with LightGBM); subscriptions, forecast-ingest (zip + shared layer) |
| DynamoDB (on demand) | live status, forecast cache, tracked trains, subscriptions, timetable, ledger |
| EventBridge | poller every 15 min, forecasts every 3 h, hourly cleanup |
| SNS | one topic per email subscription, plus the ops alarm topic |
| S3 | models, replays, raw feed snapshots (30-day lifecycle) |
| Bedrock | Claude Haiku 4.5 explanations in English and Hindi |
| SSM Parameter Store | RailRadar key, app secret |
| CloudWatch | EMF metrics, 5 alarms, `fog-mode-demo` dashboard |
| AWS Budgets | $20/month with alerts at $10 and $20 |

API contract: [`api/openapi.yaml`](api/openapi.yaml) (OpenAPI 3.1), with example responses in
[`api/examples/`](api/examples).

| Route | Purpose |
|---|---|
| `POST /v1/journeys/risk` | Connection risk for a two-train journey |
| `POST /v1/journeys/explain` | Plain-language explanation (en / hi) |
| `POST /v1/subscriptions` | Email alerts for a journey |
| `GET/DELETE /v1/subscriptions/{sub_id}` | Status / unsubscribe |
| `GET /v1/replays`, `GET /v1/replays/{replay_id}` | Replay index and files |
| `GET /v1/corridor` | Stations and trains the app supports |
| `GET /v1/health` | Feed freshness, quota, model version, evidence cap |

---

## Repository layout

```
web/          Next.js 16 + React 19 + TypeScript + Tailwind v4 front end (Amplify)
services/     Lambda handlers (risk, subscriptions, poller, forecast_ingest) + shared fogcommon
infra/        SAM template, Makefile, serving Dockerfile
api/          OpenAPI contract and example responses
fare/         Data contracts, features, baselines, FARE engine, alerts, evidence ladder, replay engine
data/         corridor.yaml and the data-pipeline scripts (raw/processed data are git-ignored)
eval/         Frozen population, gate scripts, replay batch, freeze and guarded final test
reports/      Every number quoted in this README, written by scripts
tools/        mock API, timetable loader, README renderer
tests/        pytest: unit, contract, moto integration, data and model tests
docs/         Replay engine and model artefact notes, screenshots
```

## Getting started

### Web app

```bash
cd web
npm ci
npm run dev        # http://localhost:3000, labelled synthetic fixtures when no API is set
npm test           # vitest: contracts, replay honesty, journey validation
npm run build
```

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | API Gateway stage URL. Unset in a production build → "Not connected", no data; unset in `npm run dev` → labelled synthetic fixtures. |
| `NEXT_PUBLIC_DEMO_MODE` | `on` forces labelled synthetic fixtures (demo builds only; never set it on the deployed app). |
| `NEXT_PUBLIC_EVAL_REPORT_URL` | Evaluation report JSON for Results. Missing → "No score yet". |
| `NEXT_PUBLIC_FEATURE_VENDOR_DEMO` | `off` hides the vendor concept. |

### Backend and models (Python 3.11+)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . -r requirements-dev.txt
pytest -q                                  # unit, contract, moto integration, data/model tests
python tools/mock_api.py --port 3001       # local API on synthetic trains, for the web app
```

Point the web app at the mock with `NEXT_PUBLIC_API_BASE_URL=http://localhost:3001`.

### Rebuilding data, models and reports

Data and model files are never committed (`data/raw`, `data/processed`, `models/*` are
git-ignored). The pipeline, in order:

```bash
python data/build_stop_events.py          # stop_events + reports/stop_events_checks.json
python data/build_timetable.py
python -m eval.build_population           # frozen; refuses to rebuild
python -m eval.g1_audit                   # G1
python -m fare.train_baseline             # baseline-v1 + reports/baseline_dev_eval.json
python -m fare.train && python -m eval.fare_dev                     # fare-v1, G4/G5
python data/build_weather_obs.py && python data/fetch_forecasts.py && python -m eval.g3_fogproxy
python -m eval.weather_ablation
python -m eval.run_replays --stop-events <stop_events.parquet> --population eval/population.parquet \
    --start 2026-01-01 --end 2026-01-15 --out build/replays
python tools/render_readme.py             # refresh the numbers in this README
```

Full list with outputs and the serving export: [`docs/model_artifact.md`](docs/model_artifact.md).

## Deploy to AWS

Follow the [AWS and Amplify deployment guide](docs/DEPLOY.md) for the CodeBuild and local Docker routes. Upload the matching model bundle, connect the website to the API, and verify the loaded model version at `/v1/health` before sharing the site.

## Evaluation and gates

Gates G3, G4 and G5 are decided on development data only (up to 2026-01-15). The final test
window (leg-2 dates 2026-01-16 to 2026-02-07) stays unread until the `eval-freeze` tag exists.

<!-- gen:gates -->
| Gate | Rule | Result |
|---|---|---|
| G1 data audit | enough pairs, labelled pair-days and missed events | **PASS** |
| G3 fog proxy | Brier skill vs climatology > 0, hit rate >= 0.6, FAR <= 0.5 on 2025-12-01..2026-01-15 nights | **PASS** (Brier skill 0.285, hit rate 83.7%, FAR 13.5%) |
| G4 / G5 at H3 | see below | G4 **FAIL**, G5 **FAIL** → shows **facts** |
| G4 / G5 at H1 | see below | G4 **FAIL**, G5 **FAIL** → shows **facts** |
| G4 / G5 at H0 | see below | G4 **PASS**, G5 **FAIL** → shows **band** |

- G4: exact pairs, calibrated cross-fitted FARE vs best of B0/B1/B2, date-bootstrap 95% CI of Brier diff below zero.
- G5: exact pairs: ECE<=0.05, Brier vs B0 CI below zero, >=25 misses.

FARE vs the best baseline on exact pairs (Brier, lower is better; 95% date-bootstrap CI of the difference):

| Horizon | Pair-days | FARE (calibrated) | Best baseline | Difference [95% CI] | ECE FARE |
|---|---|---|---|---|---|
| H3 | 629 | 0.189 | 0.183 (B1) | +0.006 [-0.001, +0.013] | 0.032 |
| H1 | 629 | 0.181 | 0.180 (B1) | +0.001 [-0.008, +0.009] | 0.047 |
| H0 | 584 | 0.158 | 0.186 (B1) | -0.028 [-0.046, -0.010] | 0.070 |

Sources: `reports/g1_audit.json`, `reports/g3_fogproxy.json`, `reports/fare_dev_gates.json`.
<!-- /gen:gates -->

**What this means in the app:** within 12 hours of the change (H0), FARE beats every baseline and
the app shows a Low / Medium / High band. Further out (H1, H3), FARE does not beat the best
baseline, so the app shows the facts (delays, time left) and no risk number. No horizon passed G5,
so no calibrated percentage is shown to passengers yet.

### Weather ablation

<!-- gen:weather -->
| Horizon | MAE without weather (min) | MAE with weather (min) | Weather helps |
|---|---|---|---|
| H1 | 60.3 | 60.3 | yes |
| H0 | 51.5 | 51.7 | no |

Source: `reports/weather_ablation.json`.
<!-- /gen:weather -->

The difference is negligible, so weather is not a model input; fog appears as context only.

### Historical alert replay (development window, `baseline-v1`)

<!-- gen:alerts -->
| Scenario | Median warning lead (min) | Missed disruptions | False alerts | Alerts per journey | Flip-flops | Feed calls per journey |
|---|---|---|---|---|---|---|
| base | 328 | 54.4% | 28.0% | 0.24 | 0.0% | 29.4 |
| slow | 318 | 56.3% | 27.3% | 0.23 | 0.0% | 29.3 |
| patchy | 290 | 59.5% | 26.8% | 0.22 | 0.0% | 29.9 |
| degraded | 268 | 69.8% | 27.0% | 0.16 | 0.0% | 31.2 |

Model `baseline-v1`, A4 polling policy, exact pairs, 2026-01-01 to 2026-01-15, median over seeds 101, 202, 303, 404, 505; 25,320 replays in total. Targets from the spec: lead_time_median_min >= 120, missed_disruption_rate <= 0.3, false_alert_rate <= 0.4, alerts_per_journey <= 1.5, flip_flop_share < 0.05.

Source: `reports/alert_eval_dev_baseline.json` (written by `eval/run_replays.py`).
<!-- /gen:alerts -->

In this historical baseline replay, lead time, false alerts, alert volume and flip-flops met their targets; missed disruptions did not. The feed-latency scenarios were simulated.

### Reducing missed disruptions (alert-reliability study, development data)

Most missed disruptions were never alerted at all, not alerted late. The alert state machine
needed two live reports some minutes apart before escalating, so a single fresh "High" reading
close to the change was often ignored. Variant **B01** escalates on one fresh, new live report;
clearing an alert is unchanged. `fare.alerts.AlertConfig.escalate_min_live_reports` controls it:
`2` (default, the deployed behaviour) or `1` (B01).

<!-- gen:alert_fix -->
| Model | Escalation rule | Missed disruptions | 95% CI (pooled, date-clustered) | False alerts | Median warning lead (min) |
|---|---|---|---|---|---|
| baseline-v1 | current rule (2 live reports) | 54.4% | 54.7% [48.0%, 62.0%] | 28.0% | 328 |
| baseline-v1 | B01 (1 fresh live report) | 29.8% | 30.0% [25.4%, 35.7%] | 26.3% | 335 |
| fare-v1 | current rule (2 live reports) | 79.5% | n/a | 10.3% | 400 |
| fare-v1 | B01 (1 fresh live report) | 62.8% | n/a | 18.4% | 372 |

A4 polling, base feed scenario, exact pairs, 2026-01-01 to 2026-01-15, median over seeds 101, 202, 303, 404, 505. Development data only, used to choose the rule, so not an independent test.

Sources: `reports/ari/stage2/rate_ci.json`, `reports/ari/stage2/E3_baseline_B01.vsA00.json`, `reports/ari/stage2/E3_fare_B01.vsA00.json` (written by `eval/ari/experiment.py` and `eval/ari/rate_ci.py`).
<!-- /gen:alert_fix -->

With B01 the baseline model meets the missed-disruption target at its centre estimate, while the
other alert targets still hold; the interval still reaches above it. `fare-v1` misses more because
it rarely says "High" on these nights (and it saw part of this window in training, so its row is
not a fair test either). B01 is **not switched on in production** yet; that is a
team decision, not something the replay can settle.

This is a replay result, not a held-out test or a live alert rate. The H0 Brier-score comparison in [`reports/fare_dev_gates.json`](reports/fare_dev_gates.json) measures prediction quality separately. See [model and evaluation notes](docs/model_artifact.md#alert-replay-versus-prediction-scoring).

## Honesty rules

These are enforced in code and tests, not just promised:

1. **Traceable results.** The generated evaluation tables come from script outputs in `reports/`.
   The Stage 2 alert-replay table is generated from `reports/ari/stage2/`.
2. **No temporal leakage.** Features use only data available before the prediction time; the
   replay engine asserts this on every tick, and final-test outcomes are locked behind
   `eval-freeze`.
3. **Frozen population.** `eval/population.parquet` is checked against its stored hash in tests.
4. **Evidence ladder.** The API and the web contracts reject a probability without exact labels or
   a risk for a cancelled train.
5. **Replays never show the future.** Every frame is checked so nothing later than its time is
   shown, and the outcome appears only on the last frame.
6. **Synthetic data is labelled and opt-in.** Demo mode shows a badge on every screen, must be
   switched on explicitly and never replaces a failing API; Results never shows fixture numbers.
   Replay-driven alert emails say so in the subject.
7. **Predictions never read as observations.** Live readings carry their age; model delays are
   labelled "likely" and "predicted"; a missing reading is said in words, never filled in.
8. **Timestamps are always zone-aware** (UTC or IST), with the seven time names of the spec kept
   apart.

## Known limitations (at submission, 20 Dec 2026)

- **Live running status works, but only on demand or for watched journeys.** RailRadar calls
  succeed in production (checked 22 Dec 2026: `/v1/health` shows RailRadar `ok` with no failures,
  a journey check triggered two on-demand lookups, the readings were stored in DynamoDB and the
  next risk response carried them with their report time and age). The poller only polls trains
  that someone is watching, and on-demand lookups have a daily cap, so with nobody watching the
  banner shows the last reading as stale. A reading counts as fresh only for a few hours after
  RailRadar's own report time, so a train that has not left yet shows a stale reading and the
  same-day result uses the day-ahead model.
- **No final test score.** The `eval-freeze` tag was not created, so the frozen test was never
  scored. The Results page shows the development-data results instead, labelled "Not the final
  test" (`web/public/eval/dev-results.json`, written by `python tools/export_dev_results.py` from
  `reports/`). All model results in this README are on development data only.
- **Risk band on the day, facts further out.** No evaluated horizon passed the calibration gate,
  and a day or more ahead FARE was no better than the best baseline (gate G4), so a journey
  checked in advance shows "Facts only". The app now says why and asks you to check again on
  the day, instead of showing an unproven estimate.
- **Hindi covers the main path, not every page.** Navigation, landing, the journey verdict,
  explanation and change-time card switch to Hindi; Compare, Replay, Results and Business stay
  in English.
- **Alerts miss many disruptions in replay.** Under the deployed rule about half of missed
  connections get no timely warning. The B01 rule roughly halves that on development data, but is
  not switched on yet. See [Reducing missed disruptions](#reducing-missed-disruptions-alert-reliability-study-development-data).

## Team

We share responsibility for Fog Mode equally.

- **Anshika Mishra** · [@anshikamishra66](https://github.com/anshikamishra66) leads infrastructure, deployment and the passenger-facing UI. Her work includes deploying the backend on AWS, connecting the Amplify frontend to the API and configuring RailRadar access.
- **Abhinav Singh** · [@abhinav0singh](https://github.com/abhinav0singh) leads data and modelling. His work includes preparing the journey dataset, building the FARE connection-risk model and evaluating when replay alerts reach passengers.

Maintainers: [@abhinav0singh](https://github.com/abhinav0singh) and [@anshikamishra66](https://github.com/anshikamishra66).

## Licence

The Fog Mode source code is licensed under the [MIT License](LICENSE).
Copyright © 2026 Anshika Mishra and Abhinav Singh.

Data and API terms are listed in [`LICENSES.md`](LICENSES.md). Front-end credits are listed in [`web/CREDITS.md`](web/CREDITS.md).
