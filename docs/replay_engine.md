# Replay engine

Replays a real two-leg journey every 15 minutes through a simulated live feed, so alerts can be
evaluated without historical live snapshots (V4 "Historical replay engine", V4.1 A1, A3, A4, A5).

## Modules

| File | Owner | What |
|---|---|---|
| `fare/feedsim.py` | replay | A1 scenarios, latency draws, missing reports, `ProviderFeed` (latest reading with report time ≤ τ) |
| `fare/polling.py` | replay (the poller imports it) | A4: Δ clamp, intervals, halving, hard deadlines, priority, tick planner (`a4`, `free_tier`, `fixed_120`) |
| `fare/replay.py` | replay | The tick loop, the test-window lock, and the truth join after the replay |
| `fare/replay_view.py` | replay | Internal document → public `ReplayResponse` (S3/API), `assert_no_future`, `frames_until` |
| `fare/model_api.py` | replay (FARE and baselines implement it) | `RiskModel`, `EvalContext`, `RiskOutput`, `HistoryView` |
| `fare/forecast_source.py` | replay | 3-hourly forecast fetches rebuilt from the archive (A7); same values give the same hash |
| `fare/reference_model.py` | replay | **Placeholder** model so the engine runs before FARE exists. Its numbers never go in the writeup |
| `fare/alerts.py`, `fare/evidence.py`, `fare/timesem.py` | backend | The A3 evidence key and the alert state machine, used unchanged |
| `fare/replay_io.py` | replay | Phase-1 `stop_events` and `population` → journeys (columns are checked, never guessed) |
| `eval/run_replays.py`, `eval/alert_metrics.py` | replay | Batch build: replay files and alert metrics (median and range over 5 seeds) |

## What happens at each tick τ

1. **Poll.** The shared A4 planner decides which trains are polled. A polled train returns the
   provider's most advanced reading whose `provider_report_time ≤ τ`. A new reading gets
   `receipt_time = τ`, so ages include polling delay exactly as in production (A5).
2. **Context.** The `EvalContext` holds only what was knowable at τ: the live readings with their A5
   age and A4 freshness, the forecast fetch of that moment, and a `HistoryView` that returns only
   events finished before τ, never the replayed runs, and never a later run of the same train.
3. **Model.** `model.evaluate(ctx)` returns a `RiskOutput`.
4. **Evidence and alerts.** The engine builds the `EvidenceBasis` (each leg's latest report time,
   forecast content hash and issue time). It sets the kind: `live` when Δ < 12 h and the model used
   live state, `forecast` when Δ < 48 h, otherwise `none`. Then it calls `fare.alerts.step`. When
   the connection time (leg 2's scheduled departure) passes, the machine closes and the model lane stops.
   The observed and feed lanes continue until arrival.

After the last tick, and only then, the engine joins the truth: the connection outcome with MCT
30 min (exact pairs use leg 2's recorded departure, approximate pairs use its arrival delay) and
the stops that were never reported.

## Guarantees and the tests that enforce them

- Nothing after τ reaches the model: a spy model asserts on every context in every scenario.
- `receipt_time` is always a poll tick at or after `provider_report_time`.
- An unchanged cache over many ticks never alerts. A re-fetched forecast with identical values is
  not new evidence. Distinct daily forecast issues can alert 12–48 h out.
- A fixed seed reproduces the replay byte for byte, and different seeds differ. The missing share
  matches q within 1 point on 10,000 stops.
- Test-window (16 Jan – 7 Feb 2026) and Dec 2026 holdout journeys raise `TestWindowLocked` unless
  `allow_test=True` and the `eval-freeze` git tag exists (`fare.guard.require_freeze`).
- Every public frame passes `assert_no_future`: no timestamp is later than the frame's `t`, and
  `outcome` appears only on the last frame. The build refuses to write a file that fails this check.

## Public replay file (S3 `replays/<replay_id>/<scenario>.json`)

This matches the frontend's `ReplayResponse` (`web/.../replay-frame.contract.ts`). Fields beyond
that contract are extensions (`phase`, `connection_time`, `provenance`, `fare.warnings`,
`outcome.label_quality`). All times are UTC ISO 8601 with offset; the UI shows IST.

```
{ replay_id, banner, scenario, seed, synthetic, model_version,
  journey: {title, service_date, change, scheduled_slack_min, min_connection_min, connection_time,
            legs:[{leg, train, train_name, from, to, label_quality}]},
  scenario_params: {latency_min:{min,max}, latency_source: placeholder|E2, missing_share},
  window: {start, end, step_min: 15}, stops:[{leg, station, sched_arr, sched_dep}],
  selection: {window, rule, chosen_at},
  provenance: {engine_version, alerts_impl, run_id, polling_policy, age_definition, input_hashes, scenario},
  frames: [{
    t, phase: before_connection|after_connection,
    observed: [{leg, station, event, event_time, delay_min, reported_at, received_at|null}],
    feed:     [{leg, delay_min, last_station, reported_at, received_at, age_min, age_basis, fresh,
                missing_reports, polled}],
    fare:     null after the connection | {prediction_time, horizon, evidence_level, miss_probability,
                risk_band, legs:[{leg, delay_p10, delay_p50, delay_p90}], forecast_age_min,
                evidence_key, new_evidence, warnings},
    alert:    {state, action, transition, alert_id, reason},
    outcome:  null except on the last frame: {connection, leg1_arrival, leg2_departure, margin_min, ...}
  }] }
```

Lane meanings:
- **Observed** shows a stop once the provider has it (`reported_at ≤ t`). `received_at` is
  set only if our poller actually fetched that event, because the provider returns only the latest
  position, so intermediate events can be skipped. Stops that were never reported appear only in
  the outcome, at the end.
- **Feed** shows what our poller held at `t`, with its age and freshness. `missing_reports` counts
  gaps behind the train that are knowable at `t`.
- **FARE** shows the model output at `t`.

`replays/index.json` matches `ReplayIndex`. Its `outcome` is for the picker (for example "fog night,
missed"). The UI decides whether to show it before playback.

## Running

```
python -m eval.run_replays --synthetic --out build/replays          # fixtures, marked synthetic
python -m eval.run_replays --stop-events <stop_events.parquet> --population eval/population.parquet \
    --start 2026-01-01 --end 2026-01-15 --model fare.engine:FareModel --out build/replays
pytest -q tests
```

## Decisions the spec left open

- **Slider range:** from 24 h before leg 1's scheduled departure (`lead_hours`) to leg 2's
  arrival at its destination.
- **Δ for polling:** scheduled time plus `max(model P50, latest held live delay)`. A train that goes
  quiet is not dropped from polling early.
- **Missing reports:** drawn per stop, so arrival and departure go missing together. Latency is drawn per event.
- **Draws:** keyed by (seed, scenario, train, start date, seq, event), so a train run has the same
  feed in every journey that uses it.
- **Before a train has any reading:** it is polled on its interval but is never "overdue".
- **Live-to-forecast fallback:** a stale live reading switches the kind to `forecast` (the model's
  "H1 at same-day times"). That observation is new only if the forecast hash changed.
