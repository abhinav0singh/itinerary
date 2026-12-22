# Final release steps (20 Dec 2026)

Main already holds every release fix (PRs #4 and #5). The landing page is the pixel-train
design with the night-route backdrop; the fog video is for the YouTube demo only and is not
part of the website (`tools/video/make_clip.py` only builds that film clip).

1. **Sync the fork.** On `anshikamishra66/itinerary`, click *Sync fork*. Amplify builds from
   that fork's `main`, so this is what updates https://main.de0ypprt8hses.amplifyapp.com.
   Check in the Amplify console that the build for the new commit succeeds.
2. **Redeploy the backend** with CodeBuild, as in [DEPLOY.md](DEPLOY.md). This ships the poller
   change (a rejected train lookup is not a feed failure), `last_failure_reason` in
   `/v1/health`, and the 5-minute SSM key cache. The smoke test now uses a real daily pair
   (12420 NDLS→CNB, 12424 CNB→PRYJ), so the build should pass.
3. **Check health:** `GET /v1/health` should show the new `deploy_commit`, `model_version`
   `fare-v1` and `model_loaded: true`.
4. **RailRadar.** Verified working on 22 Dec 2026 (deploy `b959034`): `/v1/health` shows
   RailRadar `ok`; a journey check made two on-demand lookups, the readings landed in the
   live-status DynamoDB table and the next risk response used them (`legs[].live` filled,
   `live_data_unavailable` replaced by the age-based `live_data_stale`). `last_failure_reason`
   still shows the old 20 Dec 401 with its date; that is history, not the current state. If it
   ever fails again: `bash tools/railradar_check.sh`.
5. **Look at the live site:** landing (pixel train), Plan → Journey, Compare, Replay, Results
   (development results, labelled "Not the final test").

Not switched on: the alert-reliability rule B01 (`escalate_min_live_reports=1`; its code, harness
and results are in the repo, default stays 2 until the team decides). Not in this release: any
`eval-freeze` tag or final test run, and model retraining.
