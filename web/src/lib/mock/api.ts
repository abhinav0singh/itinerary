/**
 * SYNTHETIC FIXTURE — mock implementation of the Fog Mode API for UI development.
 * Every number produced here is a deterministic placeholder, NOT a FARE prediction, and every
 * screen that shows it carries the "Synthetic fixture" badge. Swap in the real API by setting
 * NEXT_PUBLIC_API_BASE_URL.
 */
import type {
  Alternative, Explanation, Health, JourneyRequest, Leg, RiskBand, RiskResponse, SubscribeResponse, SubscriptionStatus,
} from "@/lib/contracts";
import type { EvalReport } from "@/lib/contracts/eval";
import type { ReplayIndex, ReplayResponse, ScenarioId } from "@/lib/contracts/replay";
import { validateJourney } from "@/lib/journey";
import { STATIONS, TRAINS, FIXTURE_TIMETABLE_VERSION, stationByCode, trainByNumber } from "@/lib/mock/reference";
import { buildFixtureReplay, FIXTURES } from "@/lib/mock/replay-fixture";
import { fnv1a, mulberry32 } from "@/lib/utils";
import { istDateKey, istToIso, minutesBetween } from "@/lib/time";
import { ApiError } from "@/lib/api/errors";
import type { CorridorModel } from "@/lib/corridor";

/** Fixture scenarios the State Inspector can force (mock mode only). */
export const FIXTURE_STATES = [
  "auto", "probability", "band", "facts", "live_stale", "live_missing", "forecast_aging", "weather_unavailable",
  "cancelled", "diverted", "status_unknown", "no_alternatives", "model_unavailable", "network_error",
] as const;
export type FixtureState = (typeof FIXTURE_STATES)[number];

let forced: FixtureState = "auto";
export const setFixtureState = (s: FixtureState) => { forced = s; };
export const getFixtureState = () => forced;

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));
const bandOf = (p: number): RiskBand => (p < 0.2 ? "low" : p <= 0.5 ? "medium" : "high");
const nowIso = () => new Date().toISOString();

export function mockCorridor(): CorridorModel {
  return { stations: STATIONS, trains: TRAINS, timetable_version: FIXTURE_TIMETABLE_VERSION, synthetic: true };
}

export async function mockRisk(req: JourneyRequest): Promise<RiskResponse> {
  await delay(650);
  if (forced === "network_error") throw new ApiError("network", "Could not reach the Fog Mode API.", 0);
  if (forced === "model_unavailable") throw new ApiError("model_unavailable", "The model file is missing or invalid, so no result is shown rather than a guess.", 503);

  const today = istDateKey(Date.now());
  const v = validateJourney(req, { train: trainByNumber, station: stationByCode }, today);
  if (!v.ok || !v.leg1 || !v.leg2) {
    const first = v.issues.find((i) => i.severity === "error");
    throw new ApiError(first?.code === "not_running" ? "not_running" : "no_connection", first?.message ?? "Not a valid journey.", 422);
  }
  const seedStr = `${req.leg1_train}${req.leg2_train}${req.date}${req.change}`;
  const rng = mulberry32(parseInt(fnv1a(seedStr), 16));
  const now = Date.now();
  const hoursToChange = (Date.parse(v.leg1.arrive) - now) / 3_600_000;
  const horizon = hoursToChange <= 12 ? "H0" : hoursToChange <= 72 ? "H1" : "H3";

  // Evidence level from label quality and population, unless forced.
  let level: RiskResponse["evidence_level"] =
    !v.inPopulation ? "facts" : v.labelQuality === "exact" ? "probability" : "band";
  let reason = level === "probability" ? "calibration_passed" : level === "band" ? "approximate_label" : v.slackMin! > 240 ? "outside_population" : "timetable_unverified";
  if (forced === "probability") { level = "probability"; reason = "calibration_passed"; }
  if (forced === "band") { level = "band"; reason = "calibration_failed_bands_only"; }
  if (forced === "facts") { level = "facts"; reason = "timetable_unverified"; }
  if (forced === "live_missing" && level !== "facts") reason = "live_unavailable";

  const p = Math.round((0.06 + rng() * 0.62) * 100) / 100;
  const band = bandOf(p);
  const spread = horizon === "H0" ? 18 : horizon === "H1" ? 35 : 55;
  const p50a = Math.round(10 + rng() * 50);
  const p50b = Math.round(rng() * 15);

  const liveAvailable = horizon === "H0" && forced !== "live_missing";
  const liveAge = forced === "live_stale" ? 74 : Math.round(8 + rng() * 10);
  const deadline = hoursToChange > 3 ? 180 : hoursToChange > 1 ? 60 : 20;
  const reportedAt = new Date(now - liveAge * 60_000).toISOString();
  const live1: Leg["live"] = liveAvailable
    ? { delay_min: Math.round(p50a * 0.7), last_station: v.leg1.fromStop.station, reported_at: reportedAt, received_at: new Date(now - (liveAge - 4) * 60_000).toISOString(), age_min: liveAge, age_basis: "since_report", fresh: liveAge <= deadline, deadline_min: deadline }
    : { delay_min: null, last_station: null, reported_at: null, received_at: null, age_min: null, age_basis: "unknown", fresh: false, deadline_min: null };
  const live2: Leg["live"] = { delay_min: null, last_station: null, reported_at: null, received_at: null, age_min: null, age_basis: "unknown", fresh: false, deadline_min: null };

  const runStatus = forced === "cancelled" ? "cancelled" : forced === "diverted" ? "diverted" : forced === "status_unknown" ? "unknown" : horizon === "H0" ? "running" : "scheduled";
  const showRanges = level !== "facts" && runStatus !== "cancelled" && runStatus !== "diverted";

  const legs: RiskResponse["legs"] = [
    {
      leg: 1, train: v.leg1.train.number, train_name: v.leg1.train.name, start_date: v.leg1.startDate, from: req.from, to: req.change, at: req.change, event: "arrival",
      scheduled: v.leg1.arrive,
      delay_p10: showRanges ? Math.max(-5, p50a - spread) : null, delay_p50: showRanges ? p50a : null, delay_p90: showRanges ? p50a + spread * 1.6 : null,
      label_quality: v.inPopulation ? "exact" : "insufficient", live: live1,
      timetable: { version: FIXTURE_TIMETABLE_VERSION, verified: v.leg1.train.verified, latest_observed_run: v.leg1.train.last_seen_running },
      run_status: runStatus,
    },
    {
      leg: 2, train: v.leg2.train.number, train_name: v.leg2.train.name, start_date: v.leg2.startDate, from: req.change, to: req.to, at: req.change, event: "departure",
      scheduled: v.leg2.depart,
      delay_p10: showRanges ? 0 : null, delay_p50: showRanges ? p50b : null, delay_p90: showRanges ? p50b + Math.round(spread * 0.8) : null,
      label_quality: !v.inPopulation ? "insufficient" : v.labelQuality!, live: live2,
      timetable: { version: FIXTURE_TIMETABLE_VERSION, verified: v.leg2.train.verified, latest_observed_run: v.leg2.train.last_seen_running },
      run_status: forced === "status_unknown" ? "unknown" : "scheduled",
    },
  ];

  const alternatives = forced === "no_alternatives" ? [] : mockAlternatives(req, v.leg1.arrive, rng);

  const warnings: string[] = ["cancellation_not_modelled"];
  if (v.labelQuality === "approximate") warnings.push("approximate_departure_label", "departure_assumed_equal_arrival_delay");
  if (!v.leg1.train.verified || !v.leg2.train.verified) warnings.push("timetable_unverified");
  if (forced === "live_stale") warnings.push("live_data_stale");
  if (forced === "live_missing") warnings.push("live_data_unavailable");
  if (forced === "forecast_aging") warnings.push("forecast_aging");
  if (forced === "weather_unavailable") warnings.push("weather_unavailable");
  if (forced === "cancelled") warnings.push("train_cancelled");
  if (forced === "status_unknown") warnings.push("cancellation_status_unknown");

  const fogHidden = forced === "weather_unavailable";
  // Forecast ingest runs every 3 h; the fixture's fetch time is quantised the same way, so re-checks
  // within one cycle correctly report "no new evidence".
  const cycle = 3 * 3_600_000;
  const fetched = Math.floor(now / cycle) * cycle + 20 * 60_000 - (forced === "forecast_aging" ? 8 * 3_600_000 : 0);
  const fogAge = Math.max(1, Math.round((now - fetched) / 60_000));
  const nightOf = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }).format(new Date(v.leg1.arrive));
  const blocked = runStatus === "cancelled" || runStatus === "diverted";

  return {
    journey_id: `j_${fnv1a(seedStr)}${fnv1a(seedStr + "x").slice(0, 4)}`,
    predicted_at: nowIso(),
    horizon,
    evidence_level: blocked ? "facts" : level,
    evidence_reason: blocked ? `train_${runStatus}` : reason,
    miss_probability: !blocked && level === "probability" ? p : null,
    risk_band: !blocked && level !== "facts" ? band : null,
    scheduled_slack_min: v.slackMin!,
    min_connection_min: 30,
    legs,
    fog_risk: fogHidden
      ? null
      : {
          band: (["low", "medium", "high"] as const)[Math.floor(rng() * 3)],
          kind: "proxy",
          forecast_fetched_at: new Date(fetched).toISOString(),
          forecast_issued_at: null,
          age_min: fogAge,
          age_basis: "since_fetched",
          freshness: forced === "forecast_aging" ? "aging" : "fresh",
          driver: `${stationByCode(req.change)?.city ?? req.change}, night of ${nightOf}`,
        },
    alternatives,
    warnings,
    model_version: "fixture (not FARE)",
    timetable_version: FIXTURE_TIMETABLE_VERSION,
  };
}

function mockAlternatives(req: JourneyRequest, leg1Arrive: string, rng: () => number): Alternative[] {
  const out: Alternative[] = [];
  for (const t of TRAINS) {
    if (t.number === req.leg2_train) continue;
    const a = t.stops.find((s) => s.station === req.change);
    const b = t.stops.find((s) => s.station === req.to);
    if (!a || !b || b.seq <= a.seq || !a.sched_dep || !b.sched_arr) continue;
    for (const d of [0, 1]) {
      const base = new Date(Date.parse(leg1Arrive) + d * 86_400_000);
      const date = istDateKey(base.getTime());
      const startDate = new Date(Date.parse(date) - a.day_offset * 86_400_000).toISOString().slice(0, 10);
      const depart = istToIso(startDate, a.sched_dep, a.day_offset);
      const arrive = istToIso(startDate, b.sched_arr, b.day_offset);
      const slack = minutesBetween(leg1Arrive, depart);
      if (slack < 30 || slack > 12 * 60) continue;
      const p = Math.max(0.03, Math.min(0.9, 0.55 - slack / 400 + rng() * 0.1));
      out.push({ leg2_train: t.number, train_name: t.name, depart, arrive, slack_min: slack, risk_band: t.verified ? bandOf(p) : null, miss_probability: null, seat_availability_checked: false });
      break;
    }
  }
  const order = { low: 0, medium: 1, high: 2 } as const;
  return out.sort((x, y) => (x.risk_band === null ? 3 : order[x.risk_band]) - (y.risk_band === null ? 3 : order[y.risk_band]) || Date.parse(x.arrive) - Date.parse(y.arrive));
}

export async function mockExplain(r: RiskResponse, lang: "en" | "hi"): Promise<Explanation> {
  await delay(500);
  // Deterministic template that only restates response fields (the API's fallback path).
  const l1 = r.legs[0];
  const l2 = r.legs[1];
  const risk =
    r.evidence_level === "probability" ? `${Math.round(r.miss_probability! * 100)}% chance of missing the connection` : r.evidence_level === "band" ? `${r.risk_band} risk` : "no risk estimate (facts only)";
  const en = `Your change at ${l1.at} has ${r.scheduled_slack_min} min scheduled. FARE shows ${risk}. Train ${l1.train} is expected ${l1.delay_p50 ?? "—"} min late at ${l1.at} (range ${l1.delay_p10 ?? "—"} to ${l1.delay_p90 ?? "—"} min).${r.fog_risk ? ` Fog risk is ${r.fog_risk.band}, estimated from forecast humidity and wind (${r.fog_risk.driver}); this is not a visibility forecast.` : ""} Train ${l2.train} is ${l2.event === "departure" ? "scheduled to leave" : "due"} at the same station.`;
  const hi = `${l1.at} पर बदलने के लिए ${r.scheduled_slack_min} मिनट निर्धारित हैं। FARE के अनुसार: ${r.evidence_level === "probability" ? `कनेक्शन छूटने की संभावना ${Math.round(r.miss_probability! * 100)}%` : r.evidence_level === "band" ? `जोखिम: ${r.risk_band}` : "केवल तथ्य, कोई जोखिम अनुमान नहीं"}। ट्रेन ${l1.train} के ${l1.at} पर लगभग ${l1.delay_p50 ?? "—"} मिनट देर से पहुँचने का अनुमान है।${r.fog_risk ? " कोहरे का जोखिम पूर्वानुमान की नमी और हवा से अनुमानित है; यह दृश्यता पूर्वानुमान नहीं है।" : ""}`;
  return { journey_id: r.journey_id, lang, text: lang === "hi" ? hi : en, source: "template", bedrock_model: null, model_version: r.model_version, evidence_level: r.evidence_level };
}

/* ----------------------------------------------------------- subscriptions (in-memory mock) */

type MockSub = SubscriptionStatus & { token: string; createdAt: number; label: string };
// Mock-only persistence so the fixture survives reloads (the real state lives in DynamoDB).
const SUBS_KEY = "fogmode.mock.subscriptions";
const subs = new Map<string, MockSub>(typeof window !== "undefined" ? JSON.parse(localStorage.getItem(SUBS_KEY) ?? "[]") : []);
const saveSubs = () => typeof window !== "undefined" && localStorage.setItem(SUBS_KEY, JSON.stringify([...subs.entries()]));

export async function mockSubscribe(req: JourneyRequest, email: string): Promise<SubscribeResponse> {
  await delay(700);
  if (/fail/i.test(email)) throw new ApiError("internal", "The subscription request failed. Nothing was created; try again.", 500);
  const id = `sub_${fnv1a(email + Date.now())}${fnv1a(String(Math.random())).slice(0, 6)}`;
  const token = `tok_${fnv1a(id + "t")}${fnv1a(id + "u")}${fnv1a(id + "v")}`;
  const expires = new Date(Date.now() + 48 * 3_600_000).toISOString();
  const journeyId = `j_${fnv1a(JSON.stringify(req))}0000`;
  subs.set(id, { sub_id: id, journey_id: journeyId, state: "pending", alerts_sent: 0, last_alert_at: null, expires_at: expires, alerts: [], token, createdAt: Date.now(), label: `${req.from} → ${req.change} → ${req.to}` });
  saveSubs();
  return { sub_id: id, journey_id: journeyId, state: "pending", unsubscribe_token: token, expires_at: expires, message: "Check your inbox for an AWS confirmation email. Alerts start only after you confirm." };
}

/** Mock-only: the confirmation that SNS reconciliation would detect. */
export function mockConfirm(id: string) {
  const s = subs.get(id);
  if (s && s.state === "pending") s.state = "watching";
  saveSubs();
}

/** Mock-only: walk a subscription through elevated → alerted → cleared to preview states. */
export function mockAdvance(id: string) {
  const s = subs.get(id);
  if (!s) return;
  const order: SubscriptionStatus["state"][] = ["watching", "elevated", "alerted", "cleared"];
  const i = order.indexOf(s.state);
  if (i < 0 || i === order.length - 1) return;
  const next = order[i + 1];
  const at = new Date().toISOString();
  if (next === "alerted" || next === "cleared") {
    s.alerts = [...(s.alerts ?? []), { alert_id: `al_${fnv1a(id + next + at)}`, at, transition: `${s.state}→${next}`, kind: next === "alerted" ? "alert" : "all_clear", evidence_key: fnv1a(at), p: null, band: next === "alerted" ? "high" : "low" }];
    if (next === "alerted") { s.alerts_sent += 1; s.last_alert_at = at; }
  }
  s.state = next;
  saveSubs();
}

export async function mockGetSubscription(id: string, token: string): Promise<SubscriptionStatus> {
  await delay(300);
  const s = subs.get(id);
  if (!s) throw new ApiError("not_found", "This subscription no longer exists (it may have expired or been closed).", 404);
  if (s.token !== token) throw new ApiError("forbidden", "The unsubscribe token does not match.", 403);
  if (s.state === "pending" && Date.now() - s.createdAt > 48 * 3_600_000) s.state = "expired";
  const { token: _t, createdAt: _c, label: _l, ...status } = s;
  return status;
}

export async function mockUnsubscribe(id: string, token: string): Promise<SubscriptionStatus> {
  await delay(500);
  const s = subs.get(id);
  if (!s) throw new ApiError("not_found", "This subscription no longer exists.", 404);
  if (s.token !== token) throw new ApiError("forbidden", "The unsubscribe token does not match.", 403);
  s.state = "closed";
  s.closed_reason = "unsubscribed";
  saveSubs();
  const { token: _t, createdAt: _c, label: _l, ...status } = s;
  return status;
}

/* ----------------------------------------------------------- health, replays, eval */

export async function mockHealth(): Promise<Health> {
  await delay(200);
  const now = Date.now();
  const stale = forced === "live_stale";
  return {
    status: stale ? "degraded" : "ok",
    now: new Date(now).toISOString(),
    model_version: "fixture (not FARE)",
    model_loaded: true,
    evidence_cap: "probability",
    deploy_commit: "local",
    feeds: {
      railradar: { status: stale ? "stale" : "ok", last_success_at: new Date(now - (stale ? 74 : 9) * 60_000).toISOString(), age_min: stale ? 74 : 9, consecutive_failures: stale ? 3 : 0, quota: { date: istDateKey(now), used_scheduled: 6, limit_scheduled: 13, used_ondemand: 1, limit_ondemand: 3, month_used: 212, month_limit: 500 } },
      forecast: { status: "ok", last_complete_refresh_at: new Date(now - 52 * 60_000).toISOString(), age_min: 52, age_basis: "since_fetched", freshness: "fresh", points: 6, content_hash: "fx" },
      timetable: { version: FIXTURE_TIMETABLE_VERSION, loaded_at: new Date(now - 7 * 3_600_000).toISOString() },
    },
  };
}

export async function mockReplayIndex(): Promise<ReplayIndex> {
  await delay(150);
  return {
    replays: FIXTURES.map((f) => ({
      replay_id: f.replay_id,
      title: f.title,
      window: "synthetic",
      outcome: buildFixtureReplay(f, "base").frames.at(-1)!.outcome!.connection,
      scenarios: ["base", "slow", "patchy", "degraded"],
      chosen_at: null,
      synthetic: true,
      service_date: f.serviceDate,
    })),
  };
}

const replayCache = new Map<string, ReplayResponse>();
export async function mockReplay(id: string, scenario: ScenarioId): Promise<ReplayResponse> {
  await delay(250);
  const k = `${id}/${scenario}`;
  if (!replayCache.has(k)) {
    const fx = FIXTURES.find((f) => f.replay_id === id);
    if (!fx) throw new ApiError("not_found", "Replay not found.", 404);
    replayCache.set(k, buildFixtureReplay(fx, scenario));
  }
  return replayCache.get(k)!;
}

/** The mock eval report is unavailable: metrics only ever come from eval/ artifacts. */
export async function mockEvalReport(): Promise<EvalReport | null> {
  await delay(200);
  return null;
}
