/**
 * Replay contract (frames). Matches openapi.yaml ReplayResponse
 * ({replay_id, banner, scenario, seed, journey, frames[{t, …}]}) and fixes the frame shape.
 *
 * V4 "Historical replay engine" + V4.1 A3/A5. A frame at t holds only what was knowable at t:
 *  - observed: actual stop times whose simulated report was *received* by t
 *  - feed: the latest received reading per leg, with age (A5)
 *  - fare: the evaluation in force at t, with its evidence key and whether it was new evidence
 *  - alert: the alert machine's state and the action at this tick
 *  - outcome: null on every frame except the last
 * The UI selects the latest frame with frame.t ≤ τ and asserts the frame holds nothing later
 * than its own t (lib/replay/snapshot.ts).
 */
import { z } from "zod";
import { EvidenceLevel, Horizon, IsoTime, LabelQuality, RiskBand, StationCode, SubscriptionState, TrainNumber, AgeBasis } from "./index";

export const ScenarioId = z.enum(["base", "slow", "patchy", "degraded"]);
export type ScenarioId = z.infer<typeof ScenarioId>;
export const REPLAY_BANNER = "Historical replay: simulated feed, not live data" as const;

const LegNo = z.union([z.literal(1), z.literal(2)]);

export const FrameObserved = z.object({
  leg: LegNo,
  station: StationCode,
  event: z.enum(["arrival", "departure"]),
  event_time: IsoTime,
  delay_min: z.number(),
  reported_at: IsoTime,
  /** null when the provider had it but our poller never fetched it (poller sees latest position only). */
  received_at: IsoTime.nullable(),
});
export type FrameObserved = z.infer<typeof FrameObserved>;

export const FrameFeed = z.object({
  leg: LegNo,
  delay_min: z.number().nullable(),
  last_station: StationCode.nullable(),
  reported_at: IsoTime.nullable(),
  received_at: IsoTime.nullable(),
  age_min: z.number().nullable(),
  age_basis: AgeBasis,
  fresh: z.boolean(),
  /** Stops whose event has happened but which the feed never reported (missing share q). */
  missing_reports: z.number().int(),
  polled: z.boolean().optional(),
});
export type FrameFeed = z.infer<typeof FrameFeed>;

export const FrameFare = z.object({
  prediction_time: IsoTime,
  horizon: Horizon,
  evidence_level: EvidenceLevel,
  miss_probability: z.number().min(0).max(1).nullable(),
  risk_band: RiskBand.nullable(),
  legs: z.array(z.object({ leg: LegNo, delay_p10: z.number().nullable(), delay_p50: z.number().nullable(), delay_p90: z.number().nullable() })),
  forecast_age_min: z.number().nullable(),
  evidence_key: z.string(),
  new_evidence: z.boolean(),
  warnings: z.array(z.string()).optional(),
});
export type FrameFare = z.infer<typeof FrameFare>;

export const FrameAlert = z.object({
  state: SubscriptionState,
  action: z.string(), // alert | all_clear | transition | no_new_evidence | stale_hold | hold | no_signal …
  transition: z.string().nullable(),
  alert_id: z.string().nullable(),
  reason: z.string().nullable(),
});
export type FrameAlert = z.infer<typeof FrameAlert>;

export const Outcome = z.object({
  connection: z.enum(["connected", "missed"]),
  leg1_arrival: IsoTime,
  leg2_departure: IsoTime,
  margin_min: z.number(),
  label_quality: z.string().optional(),
  leg2_departure_basis: z.string().optional(),
});
export type Outcome = z.infer<typeof Outcome>;

export const Frame = z.object({
  t: IsoTime,
  /** fare is null after the connection time; observed/feed continue to arrival. */
  phase: z.enum(["before_connection", "after_connection"]).optional(),
  observed: z.array(FrameObserved),
  feed: z.array(FrameFeed),
  fare: FrameFare.nullable(),
  alert: FrameAlert,
  outcome: Outcome.nullable(),
});
export type Frame = z.infer<typeof Frame>;

export const ReplayStop = z.object({
  leg: LegNo,
  station: StationCode,
  name: z.string().nullable().optional(),
  sched_arr: IsoTime.nullable(),
  sched_dep: IsoTime.nullable(),
});
export type ReplayStop = z.infer<typeof ReplayStop>;

export const ReplayResponse = z.object({
  replay_id: z.string(),
  banner: z.literal(REPLAY_BANNER),
  scenario: ScenarioId,
  seed: z.number().int(),
  journey: z.object({
    title: z.string(),
    service_date: z.string(),
    change: StationCode,
    scheduled_slack_min: z.number(),
    min_connection_min: z.number(),
    connection_time: IsoTime.optional(),
    legs: z.array(z.object({ leg: LegNo, train: TrainNumber, train_name: z.string(), from: StationCode, to: StationCode, label_quality: LabelQuality })),
  }),
  scenario_params: z
    .object({ latency_min: z.object({ min: z.number().nullable(), max: z.number().nullable() }), latency_source: z.enum(["placeholder", "E2"]), missing_share: z.number() })
    .optional(),
  window: z.object({ start: IsoTime, end: IsoTime, step_min: z.number().int().positive() }).optional(),
  stops: z.array(ReplayStop).optional(),
  selection: z.object({ window: z.string(), rule: z.string(), chosen_at: IsoTime.nullable() }).optional(),
  model_version: z.string().optional(),
  synthetic: z.boolean().optional(), // true on fixtures and synthetic engine samples
  provenance: z.record(z.string(), z.unknown()).optional(),
  frames: z.array(Frame).min(1),
});
export type ReplayResponse = z.infer<typeof ReplayResponse>;

export const ReplayIndex = z.object({
  replays: z.array(
    z.object({
      replay_id: z.string(),
      title: z.string(),
      window: z.string(),
      outcome: z.enum(["missed", "connected"]).nullable().optional(),
      scenarios: z.array(z.string()),
      chosen_at: z.string().nullable().optional(),
      synthetic: z.boolean().optional(),
      pair_id: z.string().optional(),
      featured: z.boolean().optional(),
      service_date: z.string().optional(),
    }),
  ),
});
export type ReplayIndex = z.infer<typeof ReplayIndex>;
