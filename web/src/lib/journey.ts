/**
 * Client-side journey validation (R03/R04, V4.1 A7). The API is the authority; this gives the
 * passenger immediate, explained feedback before submitting. Pure functions, unit tested.
 */
import type { JourneyRequest } from "@/lib/contracts";
import type { Station, Train } from "@/lib/corridor";
import { istToIso, minutesBetween, weekdayMon0, WEEKDAYS } from "@/lib/time";

export const MIN_CONNECTION_MIN = 30;
export const POPULATION_SLACK = { min: 30, max: 240 }; // A9 frozen population
export const MAX_DAYS_AHEAD = 7; // A7 future dates

export type Issue = { field: "leg1" | "leg2" | "transfer" | "dates" | "corridor"; code: string; message: string; severity: "error" | "warning" };

export type LegPlan = {
  train: Train;
  fromStop: Train["stops"][number];
  toStop: Train["stops"][number];
  /** Calendar date the train started from its origin (IST). */
  startDate: string;
  depart: string; // ISO
  arrive: string; // ISO
};

export type ValidationResult = {
  ok: boolean;
  issues: Issue[];
  leg1?: LegPlan;
  leg2?: LegPlan;
  slackMin?: number;
  inPopulation?: boolean;
  labelQuality?: "exact" | "approximate";
};

function addDays(date: string, n: number) {
  const [y, m, d] = date.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + n));
  return dt.toISOString().slice(0, 10);
}

export function planLeg(train: Train, from: string, to: string, boardDate: string, field: "leg1" | "leg2", issues: Issue[]): LegPlan | undefined {
  const fromStop = train.stops.find((s) => s.station === from);
  const toStop = train.stops.find((s) => s.station === to);
  if (!fromStop) {
    issues.push({ field, code: "station_not_on_route", message: `${train.number} ${train.name} does not stop at ${from}.`, severity: "error" });
    return;
  }
  if (!toStop) {
    issues.push({ field, code: "station_not_on_route", message: `${train.number} ${train.name} does not stop at ${to}.`, severity: "error" });
    return;
  }
  if (toStop.seq <= fromStop.seq) {
    issues.push({ field, code: "wrong_direction", message: `${train.number} reaches ${to} before ${from}; check the direction of travel.`, severity: "error" });
    return;
  }
  if (!fromStop.sched_dep || !toStop.sched_arr) {
    issues.push({ field, code: "no_schedule", message: `No scheduled time for this segment of ${train.number}.`, severity: "error" });
    return;
  }
  // The passenger gives the date they board at `from`; the train started day_offset days earlier.
  const startDate = addDays(boardDate, -fromStop.day_offset);
  const wd = weekdayMon0(startDate);
  if (!train.operating_days.includes(wd)) {
    const runs = train.operating_days.map((d) => WEEKDAYS[d]).join(", ");
    issues.push({ field, code: "not_running", message: `${train.number} does not run on ${WEEKDAYS[wd]} from its origin (runs ${runs}).`, severity: "error" });
  }
  if (!train.verified) {
    issues.push({ field, code: "timetable_unverified", message: `${train.number}'s timetable is unverified (too few recent runs). Only facts can be shown, no risk estimate.`, severity: "warning" });
  }
  const depart = istToIso(startDate, fromStop.sched_dep, fromStop.day_offset);
  const arrive = istToIso(startDate, toStop.sched_arr, toStop.day_offset);
  return { train, fromStop, toStop, startDate, depart, arrive };
}

export function validateJourney(
  req: JourneyRequest,
  lookups: { train: (n: string) => Train | undefined; station: (c: string) => Station | undefined },
  today: string,
): ValidationResult {
  const issues: Issue[] = [];
  for (const c of [req.from, req.change, req.to]) {
    if (!lookups.station(c)) issues.push({ field: "corridor", code: "unsupported_station", message: `${c} is outside the Delhi–Patna corridor this version supports.`, severity: "error" });
  }
  if (req.from === req.change || req.change === req.to || req.from === req.to)
    issues.push({ field: "transfer", code: "same_station", message: "Origin, change and destination must be three different stations.", severity: "error" });
  const t1 = lookups.train(req.leg1_train);
  const t2 = lookups.train(req.leg2_train);
  if (!t1) issues.push({ field: "leg1", code: "unknown_train", message: `Train ${req.leg1_train} is not in the corridor timetable.`, severity: "error" });
  if (!t2) issues.push({ field: "leg2", code: "unknown_train", message: `Train ${req.leg2_train} is not in the corridor timetable.`, severity: "error" });
  if (t1 && t2 && t1.number === t2.number)
    issues.push({ field: "leg2", code: "same_train", message: "Both legs use the same train; this is a direct journey, not a connection.", severity: "error" });
  const diff = Math.round((Date.parse(req.date) - Date.parse(today)) / 86_400_000);
  if (diff < 0) issues.push({ field: "dates", code: "in_past", message: "The travel date is in the past. Past journeys can be explored in the Replay Lab.", severity: "error" });
  if (diff > MAX_DAYS_AHEAD) issues.push({ field: "dates", code: "too_far_ahead", message: `Journeys can be checked up to ${MAX_DAYS_AHEAD} days ahead.`, severity: "error" });
  if (issues.some((i) => i.severity === "error") || !t1 || !t2) return { ok: false, issues };

  const leg1 = planLeg(t1, req.from, req.change, req.date, "leg1", issues);
  if (!leg1) return { ok: false, issues };
  // Leg 2 boards at the change station: explicit date, else the first departure after leg 1 arrives.
  let leg2: LegPlan | undefined;
  if (req.leg2_date) {
    leg2 = planLeg(t2, req.change, req.to, req.leg2_date, "leg2", issues);
  } else {
    const arrDate = leg1.arrive;
    const sameDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(arrDate));
    for (const d of [sameDay, addDays(sameDay, 1)]) {
      const probe: Issue[] = [];
      const p = planLeg(t2, req.change, req.to, d, "leg2", probe);
      if (p && !probe.some((i) => i.severity === "error") && Date.parse(p.depart) > Date.parse(leg1.arrive)) {
        leg2 = p;
        issues.push(...probe);
        break;
      }
    }
    if (!leg2) {
      issues.push({ field: "leg2", code: "no_connection", message: `${t2.number} has no departure from ${req.change} after leg 1 arrives on a day it runs.`, severity: "error" });
      return { ok: false, issues };
    }
  }
  if (!leg2) return { ok: false, issues };

  const slackMin = minutesBetween(leg1.arrive, leg2.depart);
  if (slackMin < 0) {
    issues.push({ field: "transfer", code: "departs_before_arrival", message: `Leg 2 is scheduled to leave ${-slackMin} min before leg 1 arrives. Times after midnight belong to the next day.`, severity: "error" });
  } else if (slackMin < MIN_CONNECTION_MIN) {
    issues.push({ field: "transfer", code: "below_mct", message: `Only ${slackMin} min scheduled to change, under the ${MIN_CONNECTION_MIN}-min minimum connection time.`, severity: "error" });
  }
  const inPopulation = slackMin >= POPULATION_SLACK.min && slackMin <= POPULATION_SLACK.max && t1.verified && t2.verified;
  if (slackMin > POPULATION_SLACK.max)
    issues.push({ field: "transfer", code: "outside_population", message: `${Math.round(slackMin / 60)} h scheduled slack is outside the validated 30–240 min range, so only facts can be shown.`, severity: "warning" });

  const labelQuality = leg2.fromStop.seq === 1 ? "exact" : "approximate";
  return { ok: !issues.some((i) => i.severity === "error"), issues, leg1, leg2, slackMin, inPopulation, labelQuality };
}
