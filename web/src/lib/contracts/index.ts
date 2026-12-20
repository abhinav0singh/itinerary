/**
 * Shared API contracts for the Fog Mode web UI.
 *
 * Mirrors shared/api/openapi.yaml (Fog Mode API 1.0.0, from the backend thread), which follows
 * V4 "API contracts" and V4.1 A2/A3/A5/A6/A7. Every response is parsed with these schemas, so a
 * contract drift shows up as a visible contract error, never as a silently wrong number.
 *
 * UI-only additions are marked "(ui ext)" and are optional, so real responses stay valid.
 */
import { z } from "zod";

/* ------------------------------------------------------------------ primitives */

/** Train numbers are 5-char strings; leading zeros are significant (R02). */
export const TrainNumber = z.string().regex(/^\d{5}$/, "Train numbers have 5 digits");
export const StationCode = z.string().regex(/^[A-Z]{1,5}$/);
export const IsoTime = z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?([+-]\d{2}:\d{2}|Z)$/);
export const IsoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);

export const EvidenceLevel = z.enum(["probability", "band", "facts"]);
export type EvidenceLevel = z.infer<typeof EvidenceLevel>;
export const RiskBand = z.enum(["low", "medium", "high"]);
export type RiskBand = z.infer<typeof RiskBand>;
export const Horizon = z.enum(["H0", "H1", "H3"]);
export type Horizon = z.infer<typeof Horizon>;
export const LabelQuality = z.enum(["exact", "approximate", "insufficient"]);
export type LabelQuality = z.infer<typeof LabelQuality>;
/** A5: which clock an age is measured against. */
export const AgeBasis = z.enum(["since_report", "since_received", "since_issued", "since_fetched", "unknown"]);
export type AgeBasis = z.infer<typeof AgeBasis>;
/** (ui ext) reported run status; requested from the API as `run_status`. */
export const RunStatus = z.enum(["scheduled", "running", "cancelled", "diverted", "unknown"]);
export type RunStatus = z.infer<typeof RunStatus>;

/* ------------------------------------------------------------------ errors */

export const ErrorCode = z.enum([
  "bad_request", "invalid_station", "invalid_train", "invalid_date", "not_running", "cancelled",
  "no_connection", "forbidden", "not_found", "throttled", "model_unavailable", "internal",
]);
export const ApiErrorBody = z.object({
  error: z.object({ code: ErrorCode, message: z.string(), details: z.record(z.string(), z.unknown()).optional() }),
});
export type ApiErrorBody = z.infer<typeof ApiErrorBody>;

/* ------------------------------------------------------------------ corridor (planner) */

export const CorridorStation = z.object({
  code: StationCode,
  name: z.string(),
  name_hi: z.string().nullable().optional(),
  // (ui ext) coordinates for the map; when absent the map uses its built-in station table.
  lat: z.number().optional(),
  lon: z.number().optional(),
});
export type CorridorStation = z.infer<typeof CorridorStation>;

export const CorridorTrain = z.object({
  number: TrainNumber,
  name: z.string(),
  verified: z.boolean(),
  running_days: z.array(z.enum(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])).optional(),
  stops: z.array(StationCode),
  // (ui ext) scheduled times per stop for client-side validation and timeline.
  times: z
    .array(z.object({ station: StationCode, seq: z.number().int().optional(), arr: z.string().nullable(), dep: z.string().nullable(), day_offset: z.number().int() }))
    .optional(),
  latest_observed_run: IsoDate.nullable().optional(),
  origin: StationCode.optional(),
});
export type CorridorTrain = z.infer<typeof CorridorTrain>;

export const Corridor = z.object({
  timetable_version: z.string(),
  stations: z.array(CorridorStation),
  change_stations: z.array(StationCode),
  trains: z.array(CorridorTrain),
});
export type Corridor = z.infer<typeof Corridor>;

/* ------------------------------------------------------------------ journey request */

export const JourneyRequest = z.object({
  date: IsoDate, // boarding date of leg 1 at `from`, IST
  from: StationCode,
  change: StationCode,
  to: StationCode,
  leg1_train: TrainNumber,
  leg2_train: TrainNumber,
  leg2_date: IsoDate.optional(),
  lang: z.enum(["en", "hi"]).optional(),
});
export type JourneyRequest = z.infer<typeof JourneyRequest>;

/* ------------------------------------------------------------------ risk response */

export const LiveReading = z.object({
  delay_min: z.number().nullable(),
  last_station: z.string().nullable(),
  reported_at: IsoTime.nullable(),
  received_at: IsoTime.nullable(),
  age_min: z.number().nullable(),
  age_basis: AgeBasis,
  fresh: z.boolean(),
  deadline_min: z.number().nullable().optional(),
});
export type LiveReading = z.infer<typeof LiveReading>;

export const Leg = z.object({
  leg: z.union([z.literal(1), z.literal(2)]),
  train: TrainNumber,
  train_name: z.string().nullable().optional(),
  start_date: IsoDate.optional(),
  from: StationCode,
  to: StationCode,
  at: StationCode,
  event: z.enum(["arrival", "departure"]),
  scheduled: IsoTime,
  delay_p10: z.number().nullable(),
  delay_p50: z.number().nullable(),
  delay_p90: z.number().nullable(),
  label_quality: LabelQuality,
  live: LiveReading,
  timetable: z.object({ version: z.string(), verified: z.boolean(), latest_observed_run: IsoDate.nullable() }),
  run_status: RunStatus.optional(), // (ui ext, requested)
});
export type Leg = z.infer<typeof Leg>;

export const FogRisk = z.object({
  band: RiskBand,
  kind: z.literal("proxy"),
  forecast_fetched_at: IsoTime.nullable(),
  forecast_issued_at: IsoTime.nullable(),
  age_min: z.number().nullable(),
  age_basis: AgeBasis,
  freshness: z.enum(["fresh", "aging"]),
  driver: z.string().nullable(),
});
export type FogRisk = z.infer<typeof FogRisk>;

export const Alternative = z.object({
  leg2_train: TrainNumber,
  train_name: z.string().nullable().optional(),
  depart: IsoTime,
  arrive: IsoTime,
  slack_min: z.number().int(),
  risk_band: RiskBand.nullable(),
  miss_probability: z.number().min(0).max(1).nullable().optional(),
  seat_availability_checked: z.literal(false),
});
export type Alternative = z.infer<typeof Alternative>;

export const RiskWarning = z.enum([
  "cancellation_not_modelled", "approximate_departure_label", "no_history_for_pair",
  "live_data_unavailable", "live_data_stale", "weather_unavailable", "forecast_aging",
  "timetable_unverified", "cancellation_status_unknown", "baseline_engine",
  "departure_assumed_equal_arrival_delay", "train_cancelled",
]);
export type RiskWarning = z.infer<typeof RiskWarning>;

export const RiskResponse = z
  .object({
    journey_id: z.string(),
    predicted_at: IsoTime,
    horizon: Horizon,
    evidence_level: EvidenceLevel,
    evidence_reason: z.string(),
    miss_probability: z.number().min(0).max(1).nullable(),
    risk_band: RiskBand.nullable(),
    scheduled_slack_min: z.number().int(),
    min_connection_min: z.number().int().optional(),
    legs: z.array(Leg).length(2),
    fog_risk: FogRisk.nullable(),
    alternatives: z.array(Alternative),
    warnings: z.array(z.string()),
    model_version: z.string(),
    timetable_version: z.string(),
    refresh_requested: z.boolean().optional(),
  })
  .superRefine((r, ctx) => {
    if (r.evidence_level !== "probability" && r.miss_probability !== null)
      ctx.addIssue({ code: "custom", message: "miss_probability must be null unless evidence_level is probability" });
    if (r.evidence_level === "probability" && r.miss_probability === null)
      ctx.addIssue({ code: "custom", message: "probability level needs miss_probability" });
    if (r.evidence_level === "facts" && r.risk_band !== null)
      ctx.addIssue({ code: "custom", message: "risk_band must be null at the facts level" });
  });
export type RiskResponse = z.infer<typeof RiskResponse>;

export const Explanation = z.object({
  journey_id: z.string(),
  lang: z.enum(["en", "hi"]),
  text: z.string().max(1200),
  source: z.enum(["bedrock", "template"]),
  bedrock_model: z.string().nullable().optional(),
  model_version: z.string(),
  evidence_level: EvidenceLevel,
});
export type Explanation = z.infer<typeof Explanation>;

/* ------------------------------------------------------------------ subscriptions (A6) */

export const SubscriptionState = z.enum(["pending", "watching", "elevated", "alerted", "cleared", "closed", "expired"]);
export type SubscriptionState = z.infer<typeof SubscriptionState>;

export const SubscribeRequest = z.object({ journey: JourneyRequest, email: z.string().email().max(254), lang: z.enum(["en", "hi"]).optional() });
export type SubscribeRequest = z.infer<typeof SubscribeRequest>;

export const SubscribeResponse = z.object({
  sub_id: z.string(),
  journey_id: z.string(),
  state: z.literal("pending"),
  unsubscribe_token: z.string(),
  expires_at: IsoTime,
  message: z.string(),
});
export type SubscribeResponse = z.infer<typeof SubscribeResponse>;

export const AlertRecord = z.object({
  alert_id: z.string(),
  at: IsoTime,
  transition: z.string(),
  kind: z.enum(["alert", "all_clear"]).optional(),
  evidence_key: z.string().optional(),
  p: z.number().nullable().optional(),
  band: RiskBand.nullable().optional(),
});
export type AlertRecord = z.infer<typeof AlertRecord>;

export const SubscriptionStatus = z.object({
  sub_id: z.string(),
  journey_id: z.string(),
  state: SubscriptionState,
  closed_reason: z.string().nullable().optional(),
  alerts_sent: z.number().int(),
  last_alert_at: IsoTime.nullable(),
  last_p: z.number().nullable().optional(),
  last_band: RiskBand.nullable().optional(),
  expires_at: IsoTime,
  alerts: z.array(AlertRecord).optional(), // (ui ext, requested) alert history for E14
});
export type SubscriptionStatus = z.infer<typeof SubscriptionStatus>;

/* ------------------------------------------------------------------ health */

export const Health = z.object({
  status: z.enum(["ok", "degraded", "down"]),
  now: IsoTime,
  model_version: z.string(),
  model_loaded: z.boolean(),
  evidence_cap: EvidenceLevel.optional(),
  deploy_commit: z.string(),
  feeds: z.object({
    railradar: z.object({
      status: z.enum(["ok", "stale", "unavailable", "not_configured"]),
      last_success_at: IsoTime.nullable(),
      age_min: z.number().nullable(),
      consecutive_failures: z.number().int().optional(),
      last_failure_at: IsoTime.nullable().optional(),
      last_failure_reason: z.string().nullable().optional(),
      quota: z.object({
        date: IsoDate,
        used_scheduled: z.number().int(),
        limit_scheduled: z.number().int(),
        used_ondemand: z.number().int(),
        limit_ondemand: z.number().int(),
        month_used: z.number().int().optional(),
        month_limit: z.number().int().optional(),
      }),
    }),
    forecast: z.object({
      status: z.enum(["ok", "partial", "stale", "unavailable"]),
      last_complete_refresh_at: IsoTime.nullable(),
      age_min: z.number().nullable(),
      age_basis: AgeBasis,
      freshness: z.enum(["fresh", "aging", "stale"]),
      points: z.number().int(),
      content_hash: z.string().nullable().optional(),
    }),
    timetable: z.object({ version: z.string().nullable(), loaded_at: IsoTime.nullable() }),
  }),
});
export type Health = z.infer<typeof Health>;

/* ------------------------------------------------------------------ wrapper for the UI */

/** Every adapter result carries where it came from, so the UI can label synthetic data. */
export type Sourced<T> = { data: T; source: "api" | "mock"; receivedAt: string };
