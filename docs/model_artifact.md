# Model artifacts and data hand-offs (Member A → services, replay, UI)

All values in these files are produced by scripts; nothing here is typed by hand.

## Pipeline (re-runnable, in order)
```
python data/build_stop_events.py      # data/processed/stop_events.parquet, reports/stop_events_checks.json, eval/feed_q.json
python data/build_timetable.py        # data/processed/timetable_{stops,trains}.parquet, reports/timetable.json
python -m eval.build_population      # eval/population.parquet + .sha256 (frozen; refuses to rebuild)
python -m eval.g1_audit              # reports/g1_audit.{json,md}, data/processed/pair_days.parquet
python -m fare.train_baseline        # models/baseline-v1/*, reports/baseline_dev_eval.json
python -m fare.export_serving baseline-v1
python -m fare.export_backend baseline-v1   # baseline.json, manifest.json, timetable.json
```

## stop_events (data/processed/stop_events.parquet)
Corridor trains only (>= 2 corridor stations incl. >= 1 change station), both configs.
Key `(source, train_number, start_date, seq)`. Columns: train_number (5-char), start_date,
seq, station_code, sched_arr, sched_dep, act_arr, act_dep (tz-aware IST), arr_delay_min,
dep_delay_min, arr_reported, dep_reported, source (kaggle|ntes), category, status,
run_quality, train_name. Failing runs are dropped whole and counted.

## Frozen population (eval/population.parquet)
pair_id `<S>-<leg1>-<leg2>` (backend format `<leg1>-<leg2>-<S>` is in manifest `pairs`),
station, leg1_train, leg2_train, sched times (minutes of day IST), sched_slack_min,
label_quality (exact iff leg 2 originates at S), leg1_boardings, leg2_destinations,
timetable_version. Rule in `fare/population.py`.

## pair_days (data/processed/pair_days.parquet)
One row per (pair, leg-2 start_date, source). `missed` uses MCT 30 and actual times only.
Rows in the test window (2026-01-16..02-07) and the Dec 2026 holdout have `protected=True`,
`missed=NA` and actual times nulled until the `eval-freeze` tag exists.

## models/baseline-v1/
| file | content |
|---|---|
| manifest.json | backend schema (version, engine=baseline, files, evidence_cap, variant_caps, gates, pairs) + data hashes, seed, evidence levels by horizon |
| baseline.json | backend A8 format: `delay` p10/p50/p90 per `train|station|arr|dep` (NTES last 7 runs), `b1` raw coefficients, `b1_live` same-day model |
| b1.json, b1l.json | logistic models (standardised + raw coefficients) |
| ranges.json | residual quantiles (actual − last-7 median), fit window |
| b0.json | B0 pair miss rates (smoothed) |
| evidence.json | evidence level per horizon from the development evaluation |
| history_last7.parquet | serving history for `fare.engine.SnapshotHistory` |
| sched_offsets.parquet | scheduled minutes from start-date midnight, per era/train/station |
| timetable.json | backend `tools/load_timetable.py` format |

`fare.engine.BaselineEngine` implements `fare.model_api.RiskModel` for the replay engine.

## Evidence rule (A2/A10)
probability iff on exact pairs ECE <= 0.05, Brier difference vs B0 has its 95% date-bootstrap
interval below zero, and >= 25 exact misses; band iff the interval is below zero; else facts.
Approximate pairs: band at most.

## Horizons
Training uses prediction times 96 h (H3), 36 h (H1) and 6 h (H0) before leg 2's scheduled
departure; live readings are used only within 12 h of the change.

## FARE (models/fare-v1/)
```
python -m fare.train            # LightGBM per horizon, dev-only variant selection -> lgb_<H>.txt, variants.json
python -m eval.fare_dev         # residual pool, E6, paired simulation on 1-15 Jan, calibration, G4/G5 -> gates.json
python data/build_weather_obs.py && python data/fetch_forecasts.py && python -m eval.g3_fogproxy   # E3/E4/G3
python -m eval.weather_ablation # weather in delay models? (reports/weather_ablation.json)
python -m fare.export_fare      # serving files + backend manifest (+ fog_proxy if G3 passed)
```
| file | content |
|---|---|
| lgb_H3/H1/H0.txt | LightGBM boosters predicting deviation from `base` (absent when variant is med7) |
| variants.json | selected variant per horizon |
| residual_pool.parquet, pool_meta.json | out-of-fold residuals (Dec folds), stress-band edges, paired flag |
| calibration_<H>.json | none / Platt / isotonic chosen by 5-fold date CV on exact pairs |
| gates.json | G4/G5 and evidence level per horizon (development) |
| stress_snapshot.json | serving-time corridor stress from the latest NTES day |
| history_last7.parquet, sched_offsets.parquet, timetable_* | as in baseline-v1 |

Adapters: `fare.serving.load_engine(manifest, dir)` (backend Query -> Prediction) and
`fare.fare_engine.FareRiskModel(dir)` (replay RiskModel).

## Frozen evaluation
`python -m eval.freeze` writes eval/freeze.json; commit; `git tag eval-freeze`; then
`python -m eval.final_test --window test` and `--window holdout_2026` (each refuses to run
without the tag or if any frozen file hash changed).
