# Fog Mode web app

Next.js (App Router) + TypeScript + Tailwind v4 front end for Fog Mode / FARE. Deployed by AWS Amplify Hosting from `web/` (see `../amplify.yml`).

## Run

```bash
npm ci
npm run dev          # http://localhost:3000
npm test             # contract, replay-honesty and journey-validation tests
npm run build
```

Without `NEXT_PUBLIC_API_BASE_URL` the app runs on **synthetic fixtures**. Every screen then shows a "Synthetic fixture data" badge, and the State inspector (header) can force loading, empty, error, stale and offline states. Copy `.env.example` to `.env.local` to point at a real API. No API keys belong in this app: the browser only ever sees the API base URL.

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | API Gateway stage URL. Unset → fixtures. |
| `NEXT_PUBLIC_EVAL_REPORT_URL` | `eval.v1` report JSON. Default `/eval/report.json`; if missing, Results shows "unavailable", never invented numbers. |
| `NEXT_PUBLIC_FEATURE_VENDOR_DEMO` | `off` hides the simulated vendor concept on `/business`. |

## Pages

| Route | What it is |
|---|---|
| `/` | Landing: three.js fog/locomotive hero (desktop, WebGL, motion allowed) with a static SVG poster otherwise; quick planner. |
| `/plan` | Journey planner with live validation (direction, running days, 7-day window, MCT, auto leg-2 date). |
| `/journey` | Journey Intelligence: map-first workspace, transfer card, evidence card, delay ranges, fog, alternatives, explanation, subscribe. |
| `/compare` | Timetable-supported alternatives; original journey preserved. |
| `/monitor` | My Journeys: subscriptions kept on this device as `sub_id` + token only, never the email. |
| `/unsubscribe` | Email unsubscribe link target; acts only on an explicit click. |
| `/replay` | Replay Lab: precomputed replays, scrubber, lanes, risk timeline, alert state machine and log, outcome. |
| `/intelligence` | FARE Intelligence: measured results from `eval.v1` (or "unavailable"), interactive AWS architecture. |
| `/business` | Simulated vendor concept (labelled) and developer API examples. |

## Honesty rules the code enforces

- Contracts in `src/lib/contracts` (zod) mirror `shared/api/openapi.yaml`; every response is parsed, and evidence-ladder violations (a probability without exact labels, a risk for a cancelled train) are contract errors.
- Replay frames are checked so nothing later than the frame time is shown, and the outcome appears only on the last frame (`src/lib/replay/snapshot.ts`, tested).
- Results never render fixture numbers as results. The layout preview is watermarked "SYNTHETIC PREVIEW · NOT RESULTS".

## Replays

`public/replays/` holds the replay engine's sample output. Refresh with `npm run sync:replays -- <engine output folder>`.

## Redo locally (blocked in the cloud build sandbox)

The build sandbox could not reach these registries, so equivalents were hand-written. Swap them in locally if wanted:

- shadcn/ui registry components (`npx shadcn@latest add …`) for `src/components/ui/*`.
- React Bits, Kokonut UI, Skiper UI and ThreeUI pieces for landing and card effects.
- MapLibre GL with real tiles in place of the SVG corridor schematic (`src/components/map/corridor-map.tsx`).

See `CREDITS.md` for libraries and data sources.
