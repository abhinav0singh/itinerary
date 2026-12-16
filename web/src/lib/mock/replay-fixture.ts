/**
 * SYNTHETIC FIXTURE — replay generator for UI development only.
 *
 * Produces replays in the frame contract (lib/contracts/replay.ts) from hand-made delay profiles,
 * using the V4 simulated-feed rules (latency L, missing share q, fixed seed), the V4.1 A4 polling
 * intervals and deadlines, A5 ages, and the A3 alert rule mirror. The risk numbers come from a toy
 * formula, NOT from FARE; every replay is flagged `synthetic: true` and labelled on screen.
 * The real replays come from the replay engine via GET /v1/replays/{id}.
 */
import type { Frame, FrameFare, FrameFeed, FrameObserved, ReplayResponse, ScenarioId } from "@/lib/contracts/replay";
import { REPLAY_BANNER } from "@/lib/contracts/replay";
import { stepFsm, initialFsm, type FsmMemory } from "@/lib/replay/alerts";
import { fnv1a, mulberry32, clamp } from "@/lib/utils";
import { istToIso, toMs } from "@/lib/time";
import { trainByNumber } from "@/lib/mock/reference";
import type { RiskBand } from "@/lib/contracts";

type EventSpec = { leg: 1 | 2; station: string; event: "arrival" | "departure"; sched: string; delay: number };

type FixtureSpec = {
  replay_id: string;
  title: string;
  serviceDate: string; // leg-1 start date
  leg1: { train: string; from: string; to: string };
  leg2: { train: string; from: string; to: string };
  delays: Record<string, number>; // `${leg}:${station}:${event}` → minutes
  fogBand: RiskBand;
};

const SCENARIOS: Record<ScenarioId, { label: string; min: number; max: number; q: number; seed: number }> = {
  base: { label: "Base", min: 5, max: 30, q: 0.12, seed: 1101 },
  slow: { label: "Slow feed", min: 15, max: 60, q: 0.12, seed: 2203 },
  patchy: { label: "Patchy feed", min: 5, max: 30, q: 0.32, seed: 3307 },
  degraded: { label: "Degraded", min: 15, max: 60, q: 0.5, seed: 4409 },
};

export const FIXTURES: FixtureSpec[] = [
  {
    replay_id: "fx-fog-night-missed",
    title: "Fog night, connection missed",
    serviceDate: "2026-01-21",
    leg1: { train: "12560", from: "NDLS", to: "CNB" },
    leg2: { train: "04403", from: "CNB", to: "BSB" },
    delays: {
      "1:NDLS:departure": 25, "1:ALJN:arrival": 74, "1:ALJN:departure": 78, "1:CNB:arrival": 138,
      "2:CNB:departure": 15, "2:FTP:arrival": 31, "2:PRYJ:arrival": 42, "2:MZP:arrival": 47, "2:BSB:arrival": 52,
    },
    fogBand: "high",
  },
  {
    replay_id: "fx-fog-night-held",
    title: "Fog night, connection held",
    serviceDate: "2026-01-27",
    leg1: { train: "12560", from: "NDLS", to: "CNB" },
    leg2: { train: "04403", from: "CNB", to: "BSB" },
    delays: {
      "1:NDLS:departure": 20, "1:ALJN:arrival": 56, "1:ALJN:departure": 58, "1:CNB:arrival": 46,
      "2:CNB:departure": 6, "2:FTP:arrival": 14, "2:PRYJ:arrival": 20, "2:MZP:arrival": 24, "2:BSB:arrival": 28,
    },
    fogBand: "medium",
  },
];

const MCT = 30;
const MIN = 60_000;
const iso = (ms: number) => new Date(ms).toISOString();

function legEvents(spec: FixtureSpec, legNo: 1 | 2): { events: EventSpec[]; stops: NonNullable<ReplayResponse["stops"]> } {
  const l = legNo === 1 ? spec.leg1 : spec.leg2;
  const train = trainByNumber(l.train)!;
  const from = train.stops.find((s) => s.station === l.from)!;
  const to = train.stops.find((s) => s.station === l.to)!;
  // Leg 2 starts on the leg-1 arrival date at the change station.
  let start = spec.serviceDate;
  if (legNo === 2) {
    const t1 = trainByNumber(spec.leg1.train)!;
    const ch = t1.stops.find((s) => s.station === spec.leg1.to)!;
    const d = new Date(Date.parse(spec.serviceDate) + ch.day_offset * 86_400_000);
    start = d.toISOString().slice(0, 10);
  }
  const seg = train.stops.filter((s) => s.seq >= from.seq && s.seq <= to.seq);
  const events: EventSpec[] = [];
  const stops: NonNullable<ReplayResponse["stops"]> = [];
  for (const s of seg) {
    const arr = s.sched_arr && s.seq !== from.seq ? istToIso(start, s.sched_arr, s.day_offset) : null;
    const dep = s.sched_dep && s.seq !== to.seq ? istToIso(start, s.sched_dep, s.day_offset) : null;
    stops.push({ leg: legNo, station: s.station, sched_arr: arr, sched_dep: dep });
    for (const [ev, sched] of [["arrival", arr], ["departure", dep]] as const) {
      const key = `${legNo}:${s.station}:${ev}`;
      if (sched && key in spec.delays) events.push({ leg: legNo, station: s.station, event: ev, sched, delay: spec.delays[key] });
    }
  }
  return { events, stops };
}

/** A4 base interval and hard deadline by Δ (minutes to the change). */
export function a4Policy(deltaMin: number): { interval: number | null; deadline: number | null } {
  if (deltaMin > 720) return { interval: null, deadline: null };
  if (deltaMin > 180) return { interval: 120, deadline: 180 };
  if (deltaMin > 60) return { interval: 45, deadline: 60 };
  return { interval: 15, deadline: 20 };
}

const logistic = (x: number) => 1 / (1 + Math.exp(-x));
const bandOf = (p: number): RiskBand => (p < 0.2 ? "low" : p <= 0.5 ? "medium" : "high");

export function buildFixtureReplay(spec: FixtureSpec, scenarioId: ScenarioId): ReplayResponse {
  const sc = SCENARIOS[scenarioId];
  const rng = mulberry32(sc.seed + spec.replay_id.length * 97);
  const L1 = legEvents(spec, 1);
  const L2 = legEvents(spec, 2);
  const events = [...L1.events, ...L2.events];
  const stops = [...L1.stops, ...L2.stops];

  const leg1Arr = L1.events.find((e) => e.station === spec.leg1.to && e.event === "arrival")!;
  const leg2Dep = L2.events.find((e) => e.station === spec.leg2.from && e.event === "departure")!;
  const changeSched = toMs(leg1Arr.sched);
  const leg2DepSched = toMs(leg2Dep.sched);
  const slack = Math.round((leg2DepSched - changeSched) / MIN);
  const leg1Start = toMs(L1.events[0].sched);
  const lastSched = toMs(L2.stops[L2.stops.length - 1].sched_arr!);
  const windowStart = leg1Start - 24 * 60 * MIN;
  const windowEnd = lastSched + (spec.delays[`2:${spec.leg2.to}:arrival`] ?? 0) * MIN + 15 * MIN;
  const step = 15 * MIN;

  // Simulated feed: v_e = a_e + L, missing with probability q (fixed seed).
  const reports = events.map((e) => {
    const actual = toMs(e.sched) + e.delay * MIN;
    const missing = rng() < sc.q && !(e.leg === 1 && e.station === spec.leg1.to && scenarioId === "base");
    const L = sc.min + rng() * (sc.max - sc.min);
    return { ...e, actual, reported: missing ? null : Math.round(actual + L * MIN) };
  });

  const outcomeArr = toMs(leg1Arr.sched) + leg1Arr.delay * MIN;
  const outcomeDep = toMs(leg2Dep.sched) + Math.max(0, leg2Dep.delay) * MIN;
  const margin = Math.round((outcomeDep - (outcomeArr + MCT * MIN)) / MIN);

  let fsm: FsmMemory = initialFsm();
  const lastPoll: Record<1 | 2, number> = { 1: -Infinity, 2: -Infinity };
  const received: Record<string, number> = {};
  let prevKey = "";
  let lastP = 0.3;
  const frames: Frame[] = [];

  for (let t = windowStart; t <= windowEnd; t += step) {
    const deltaMin = (changeSched - t) / MIN;
    // Trains leave polling once the connection is resolved (both change-station events have happened, plus a grace hour).
    const connectionPassed = t > Math.max(outcomeArr, outcomeDep) + 60 * MIN;
    // A4 polling on the 15-min tick; intervals halve when p is near a threshold.
    const polled: Record<1 | 2, boolean> = { 1: false, 2: false };
    for (const leg of [1, 2] as const) {
      if (connectionPassed) break;
      const pol = a4Policy(deltaMin);
      if (pol.interval === null) continue;
      const interval = lastP >= 0.3 && lastP <= 0.8 ? Math.max(15, pol.interval / 2) : pol.interval;
      if (t - lastPoll[leg] >= interval * MIN - 1) {
        lastPoll[leg] = t;
        polled[leg] = true;
        for (const r of reports) if (r.leg === leg && r.reported !== null && r.reported <= t && !(keyOf(r) in received)) received[keyOf(r)] = t;
      }
    }

    const observed: FrameObserved[] = reports
      .filter((r) => r.reported !== null && keyOf(r) in received)
      .map((r) => ({ leg: r.leg, station: r.station, event: r.event, event_time: iso(r.actual), delay_min: r.delay, reported_at: iso(r.reported!), received_at: iso(received[keyOf(r)]) }));

    const feed: FrameFeed[] = ([1, 2] as const).map((leg) => {
      const mine = observed.filter((o) => o.leg === leg).sort((a, b) => toMs(a.reported_at) - toMs(b.reported_at));
      const latest = mine[mine.length - 1];
      const dl = a4Policy(deltaMin).deadline;
      const age = latest ? Math.round((t - toMs(latest.reported_at)) / MIN) : null;
      return {
        leg,
        delay_min: latest?.delay_min ?? null,
        last_station: latest?.station ?? null,
        reported_at: latest?.reported_at ?? null,
        received_at: latest?.received_at ?? null,
        age_min: age,
        age_basis: "since_report",
        fresh: age !== null && dl !== null && age <= dl,
        missing_reports: reports.filter((r) => r.leg === leg && r.reported === null && r.actual <= t).length,
        polled: polled[leg],
      };
    });

    // Toy risk (synthetic, NOT FARE): forecast-only beyond 12 h, live-informed within 12 h.
    const kind: "live" | "forecast" | "none" = deltaMin > 48 * 60 ? "none" : deltaMin > 720 ? "forecast" : "live";
    const forecastIssue = Math.floor(t / (180 * MIN)) * 180 * MIN; // 3-hourly ingest
    const fogBoost = spec.fogBand === "high" ? 1 : spec.fogBand === "medium" ? 0.5 : 0;
    const l1 = feed[0];
    const remainingFrac = clamp(deltaMin / ((changeSched - leg1Start) / MIN), 0, 1);
    const knownDelay = l1.delay_min ?? 0;
    // Delay still to accrue after the newest reading (from where the train was when it reported).
    const fracAtReport = l1.reported_at ? clamp((changeSched - toMs(l1.reported_at)) / (changeSched - leg1Start), 0, 1) : 1;
    const ahead = (20 + 30 * fogBoost) * (kind === "live" && l1.delay_min !== null ? fracAtReport : 1);
    const est = knownDelay + ahead;
    const p =
      kind === "forecast"
        ? 0.25 + 0.18 * fogBoost
        : clamp(logistic((est - (slack - MCT)) / 15), 0.02, 0.98);
    const pRounded = Math.round(p * 100) / 100;
    const liveKey = feed.map((f) => f.reported_at ?? "-").join("|");
    const key = fnv1a(`${kind === "live" ? liveKey : ""}#${forecastIssue}#fx-model`);
    const newEvidence = key !== prevKey;
    prevKey = key;
    lastP = p;

    const fare: FrameFare | null =
      kind === "none"
        ? null
        : {
            prediction_time: iso(t),
            horizon: deltaMin > 720 ? "H1" : "H0",
            evidence_level: "probability",
            miss_probability: pRounded,
            risk_band: bandOf(p),
            legs: [
              { leg: 1, delay_p50: Math.round(est), delay_p10: Math.round(Math.max(-5, est - 15 - 25 * remainingFrac)), delay_p90: Math.round(est + 30 + 45 * remainingFrac) },
              { leg: 2, delay_p50: Math.round(6 + 8 * fogBoost), delay_p10: 0, delay_p90: Math.round(20 + 15 * fogBoost) },
            ],
            forecast_age_min: Math.round((t - forecastIssue) / MIN) + 20,
            evidence_key: key,
            new_evidence: newEvidence,
          };

    const isLast = t + step > windowEnd;
    let alert: Frame["alert"];
    if (isLast) {
      alert = { state: "closed", action: "close", transition: `${fsm.state}→closed`, alert_id: null, reason: "journey ended" };
    } else if (connectionPassed) {
      alert = { state: fsm.state, action: "no_signal", transition: null, alert_id: null, reason: "connection time passed; train removed from polling" };
    } else {
      const liveFresh = feed[0].fresh || feed[0].reported_at === null;
      const obsTime = kind === "live" ? toMs(feed[0].reported_at ?? iso(forecastIssue)) : forecastIssue;
      const r = stepFsm(fsm, { t, p: pRounded, band: bandOf(p), level: "probability", kind, obsTime, newEvidence, fresh: kind === "forecast" ? true : liveFresh });
      fsm = r.next;
      alert = {
        state: fsm.state,
        action: r.action,
        transition: r.transition,
        alert_id: r.action === "alert" || r.action === "all_clear" ? `al_${fnv1a(`${spec.replay_id}${r.transition}${key}`)}` : null,
        reason: r.reason,
      };
    }

    frames.push({
      t: iso(t),
      observed,
      feed,
      fare,
      alert,
      outcome: isLast ? { connection: margin >= 0 ? "connected" : "missed", leg1_arrival: iso(outcomeArr), leg2_departure: iso(outcomeDep), margin_min: margin } : null,
    });
  }

  const t1 = trainByNumber(spec.leg1.train)!;
  const t2 = trainByNumber(spec.leg2.train)!;
  return {
    replay_id: spec.replay_id,
    banner: REPLAY_BANNER,
    scenario: scenarioId,
    seed: sc.seed,
    synthetic: true,
    journey: {
      title: spec.title,
      service_date: spec.serviceDate,
      change: spec.leg1.to,
      scheduled_slack_min: slack,
      min_connection_min: MCT,
      legs: [
        { leg: 1, train: t1.number, train_name: t1.name, from: spec.leg1.from, to: spec.leg1.to, label_quality: "exact" },
        { leg: 2, train: t2.number, train_name: t2.name, from: spec.leg2.from, to: spec.leg2.to, label_quality: "exact" },
      ],
    },
    scenario_params: { latency_min: { min: sc.min, max: sc.max }, latency_source: "placeholder", missing_share: sc.q },
    window: { start: iso(windowStart), end: iso(frames.length ? toMs(frames[frames.length - 1].t) : windowEnd), step_min: 15 },
    stops,
    selection: { window: "synthetic", rule: "UI fixture; real replays are pre-declared from the test window or Dec 2026 holdout (V4)", chosen_at: null },
    model_version: "fixture-toy (not FARE)",
    frames,
  };
}

function keyOf(r: { leg: number; station: string; event: string }) {
  return `${r.leg}:${r.station}:${r.event}`;
}

export const SCENARIO_META = SCENARIOS;
