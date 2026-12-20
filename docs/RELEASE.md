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
4. **RailRadar.** A 401 recorded before the key was re-saved stays on `/v1/health` until the
   next real call. The poller only calls for watched journeys, and on-demand lookups have a
   daily limit, so the first fresh result comes after someone watches a journey (or after
   midnight IST for on-demand). To test the key directly: `bash tools/railradar_check.sh`.
5. **Look at the live site:** landing (pixel train), Plan → Journey, Compare, Replay, Results
   (development results, labelled "Not the final test").

Not in this release, on purpose: the alert-reliability changes (decision still open), any
`eval-freeze` tag or final test run, and model retraining.
