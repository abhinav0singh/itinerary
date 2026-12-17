# CLAUDE.md — rules for every session in this repo

Authority: Fog Mode V4 master spec, amended by the V4.1 addendum (V4.1 wins on conflicts).

1. Never type a dataset statistic, metric or count into any file by hand. Every number in
   docs comes from a script output saved under `eval/` or `reports/`.
2. No temporal leakage: every feature uses only data available before its prediction time.
   Outcomes for the final test window (leg-2 start_date 2026-01-16 to 2026-02-07) stay
   unread until the `eval-freeze` tag exists; code that computes them must refuse to run
   without that tag (`fare.guard.require_freeze()`).
3. Tests before merge: every module gets pytest tests; run `pytest -q` before commit.
4. No secrets in the repo. Read keys from environment or SSM only.
5. No data files committed. Raw and processed data live in `data/raw` and
   `data/processed`, both git-ignored. Model files go to S3 `models/fare-v{n}/`.
6. Small commits with clear messages.
7. If a fact the spec assumes turns out false in the data (a config name, a column, a
   station code), stop and report it; do not work around it silently.
8. Times: store UTC-aware or IST-aware timestamps, never naive. The seven time names of
   V4.1 A5 (event_time, provider_report_time, receipt_time, forecast_issue_time,
   forecast_fetch_time, valid_time, prediction_time) are never mixed.
9. The frozen population (`eval/population.parquet`) is never extended; its hash is in
   `eval/population.sha256` and checked by tests.
10. Gates G3, G4, G5 are decided on development data only (up to 2026-01-15).
