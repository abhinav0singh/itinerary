/**
 * Evidence ladder → display model (V4 §8, V4.1 A2, Frontend spec "Evidence ladder").
 *
 * Rules enforced here, so no component can break them:
 *  - A percentage is rendered only at the probability level, from miss_probability.
 *  - A band is never converted into a percentage.
 *  - Facts-only shows schedule, reported delay and age — no risk word at all.
 *  - Cancelled / diverted legs get no risk, only the reported status.
 */
import type { EvidenceLevel, LabelQuality, RiskBand, RiskResponse } from "@/lib/contracts";

export type Tone = "reliable" | "medium" | "disruption" | "neutral" | "fog";

export const BAND_LABEL: Record<RiskBand, string> = { low: "Low risk", medium: "Medium risk", high: "High risk" };
export const BAND_TONE: Record<RiskBand, Tone> = { low: "reliable", medium: "medium", high: "disruption" };

export const LEVEL_LABEL: Record<EvidenceLevel, string> = {
  probability: "Calibrated probability",
  band: "Risk band",
  facts: "Facts only",
};

export const LABEL_WORDING: Record<LabelQuality, string> = {
  exact: "Validated against recorded missed connections",
  approximate: "Agreement with estimated outcomes; not validation (departure time estimated)",
  insufficient: "Not enough labelled history; facts only",
};

export type EvidenceView =
  | { kind: "probability"; pct: number; band: RiskBand | null; tone: Tone; headline: string; basis: string }
  | { kind: "band"; band: RiskBand; tone: Tone; headline: string; basis: string }
  | { kind: "facts"; tone: Tone; headline: string; basis: string; reasons: string[] }
  | { kind: "no_risk"; tone: Tone; headline: string; basis: string; status: "cancelled" | "diverted" | "unknown" };

const REASON_TEXT: Record<string, string> = {
  timetable_unverified: "A train's timetable is unverified (too few recent runs).",
  no_history_for_pair: "This pair has no labelled history.",
  live_data_unavailable: "Live running data is unavailable.",
  historical_only_estimate: "Only historical patterns are available at this horizon.",
  outside_population: "The connection is outside the validated 30–240 min slack range.",
};

export function evidenceView(r: RiskResponse): EvidenceView {
  const cancelled = r.legs.find((l) => l.run_status === "cancelled");
  const diverted = r.legs.find((l) => l.run_status === "diverted");
  if (cancelled || diverted) {
    const status = cancelled ? "cancelled" : "diverted";
    const l = cancelled ?? diverted!;
    return {
      kind: "no_risk",
      tone: "disruption",
      status,
      headline: `${l.train} reported ${status}`,
      basis: "No risk is computed for a cancelled or diverted train. Cancellations are not predicted, only reported.",
    };
  }
  const exact = r.legs.every((l) => l.label_quality === "exact");
  if (r.evidence_level === "probability" && r.miss_probability !== null) {
    const pct = Math.round(r.miss_probability * 100);
    return {
      kind: "probability",
      pct,
      band: r.risk_band,
      tone: r.risk_band ? BAND_TONE[r.risk_band] : "neutral",
      headline: `${pct}% chance of missing the connection`,
      basis: LABEL_WORDING.exact,
    };
  }
  if (r.evidence_level === "band" && r.risk_band) {
    return {
      kind: "band",
      band: r.risk_band,
      tone: BAND_TONE[r.risk_band],
      headline: BAND_LABEL[r.risk_band],
      basis: exact ? "Model beats the historical baseline, but calibration is not good enough for a percentage." : LABEL_WORDING.approximate,
    };
  }
  const reasons = r.warnings.map((w) => REASON_TEXT[w]).filter(Boolean) as string[];
  return {
    kind: "facts",
    tone: "neutral",
    headline: "Facts only",
    basis: "There is not enough validated evidence to estimate risk for this journey, so only verified facts are shown.",
    reasons: reasons.length ? reasons : ["The evidence gates for a risk estimate are not met."],
  };
}

export const WARNING_TEXT: Record<string, string> = {
  cancellation_not_modelled: "Cancellations are not predicted; they are shown only when reported.",
  approximate_departure_label: "Leg 2 passes through the change station, so its departure time is estimated from its arrival.",
  no_history_for_pair: "No labelled history for this exact pair of trains.",
  timetable_unverified: "Timetable unverified: the train was not seen running often enough recently.",
  live_data_unavailable: "Live data unavailable; using the day-ahead model without live position.",
  live_data_stale: "Live reading is older than its freshness deadline.",
  forecast_aging: "Forecast is 6–12 h old (forecast aging).",
  weather_unavailable: "Weather forecast unavailable; the no-weather model is serving.",
  historical_only_estimate: "Estimate uses historical patterns only (more than 12 h before the change).",
  seat_availability_not_checked: "Seat availability is not checked.",
  train_cancelled: "A train on this journey is reported cancelled.",
  train_diverted: "A train on this journey is reported diverted.",
  status_unknown: "Cancellation status unknown.",
};

export const toneClass: Record<Tone, { text: string; bg: string; border: string; dot: string }> = {
  reliable: { text: "text-reliable", bg: "bg-reliable/10", border: "border-reliable/40", dot: "bg-reliable" },
  medium: { text: "text-medium", bg: "bg-medium/10", border: "border-medium/40", dot: "bg-medium" },
  disruption: { text: "text-disruption", bg: "bg-disruption/10", border: "border-disruption/40", dot: "bg-disruption" },
  neutral: { text: "text-winter", bg: "bg-graphite-2", border: "border-line", dot: "bg-steel" },
  fog: { text: "text-fog", bg: "bg-fog/10", border: "border-fog/40", dot: "bg-fog" },
};
