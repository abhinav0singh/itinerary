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
  probability: "Your connection",
  band: "Your connection",
  facts: "Your connection",
};

export const LABEL_WORDING: Record<LabelQuality, string> = {
  exact: "Checked against real past connections",
  approximate: "Checked against estimated past outcomes only",
  insufficient: "Not enough history to estimate",
};

export type EvidenceView =
  | { kind: "probability"; pct: number; band: RiskBand | null; tone: Tone; headline: string; basis: string }
  | { kind: "band"; band: RiskBand; tone: Tone; headline: string; basis: string }
  | { kind: "facts"; tone: Tone; headline: string; basis: string; reasons: string[] }
  | { kind: "no_risk"; tone: Tone; headline: string; basis: string; status: "cancelled" | "diverted" | "unknown" };

const REASON_TEXT: Record<string, string> = {
  timetable_unverified: "Timetable not confirmed recently.",
  no_history_for_pair: "No history for this pair of trains.",
  live_data_unavailable: "No live data.",
  historical_only_estimate: "Too far ahead to estimate.",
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
      basis: "No risk is shown for a cancelled or diverted train.",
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
      basis: exact ? "Good enough for a level, not a percentage." : LABEL_WORDING.approximate,
    };
  }
  const reasons = r.warnings.map((w) => REASON_TEXT[w]).filter(Boolean) as string[];
  return {
    kind: "facts",
    tone: "neutral",
    headline: "Facts only",
    basis: r.horizon && r.horizon !== "H0"
      ? "Risk estimates start on the day of travel. A day or more ahead, our tests found the model no better than a simple baseline, so we show facts only. Check again on the day."
      : "Not enough evidence to estimate. Showing facts only.",
    reasons: reasons.length ? reasons : ["Not enough evidence yet."],
  };
}

export const WARNING_TEXT: Record<string, string> = {
  cancellation_not_modelled: "Cancellations are not predicted.",
  approximate_departure_label: "Second train's departure time is estimated.",
  no_history_for_pair: "No history for this pair of trains.",
  timetable_unverified: "Timetable not confirmed recently.",
  live_data_unavailable: "No live data. Using the day-ahead estimate.",
  live_data_stale: "Live data is old.",
  forecast_aging: "Weather forecast is getting old.",
  weather_unavailable: "No weather forecast. Ignoring fog.",
  historical_only_estimate: "Based on past trips only.",
  seat_availability_not_checked: "Seats not checked.",
  train_cancelled: "A train is reported cancelled.",
  train_diverted: "A train is reported diverted.",
  status_unknown: "Cancellation status unknown.",
};

export const toneClass: Record<Tone, { text: string; bg: string; border: string; dot: string }> = {
  reliable: { text: "text-reliable", bg: "bg-reliable/10", border: "border-reliable/40", dot: "bg-reliable" },
  medium: { text: "text-medium", bg: "bg-medium/10", border: "border-medium/40", dot: "bg-medium" },
  disruption: { text: "text-disruption", bg: "bg-disruption/10", border: "border-disruption/40", dot: "bg-disruption" },
  neutral: { text: "text-winter", bg: "bg-graphite-2", border: "border-line", dot: "bg-steel" },
  fog: { text: "text-fog", bg: "bg-fog/10", border: "border-fog/40", dot: "bg-fog" },
};
