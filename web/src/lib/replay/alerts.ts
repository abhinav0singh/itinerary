/**
 * UI-side mirror of shared/fare/alerts.py (V4 six states + V4.1 A3), used ONLY to build the
 * synthetic replay fixtures and the unit tests. Real replays carry the backend's own
 * `alert` fields; the UI never recomputes them.
 *
 *   watching → elevated   p ≥ 0.5 (band High)
 *   elevated → watching   p < 0.4 (band Low)
 *   elevated → alerted    p ≥ 0.6 on two distinct observations (live: ≥ 15 min apart by report
 *                         time; forecast: different issues), or p ≥ 0.8 on one new fresh live one
 *   alerted  → cleared    p < 0.3 on two distinct observations
 *   cleared  → elevated   p ≥ 0.5 again
 * Guards: no new evidence → no_new_evidence; not fresh → stale_hold; facts → no_signal;
 * ≤ 3 alert emails, ≥ 60 min apart.
 */
import type { RiskBand, SubscriptionState } from "@/lib/contracts";

export type Obs = {
  t: number;
  p: number | null;
  band: RiskBand | null;
  level: "probability" | "band" | "facts";
  kind: "live" | "forecast" | "none";
  /** provider report time of the newest live reading (live) or forecast issue id (forecast) */
  obsTime: number;
  newEvidence: boolean;
  fresh: boolean;
};

export type FsmMemory = {
  state: SubscriptionState;
  highs: number[];
  lows: number[];
  alertsSent: number;
  lastAlertAt: number | null;
};

export const initialFsm = (): FsmMemory => ({ state: "watching", highs: [], lows: [], alertsSent: 0, lastAlertAt: null });

export type StepResult = { next: FsmMemory; action: string; transition: string | null; reason: string | null };

const CFG = { elevate: 0.5, deelevate: 0.4, alert: 0.6, single: 0.8, clear: 0.3, gapMin: 15, maxAlerts: 3, spacingMin: 60 };

function signal(o: Obs): "high" | "elev" | "low" | "deelev" | "mid" | null {
  if (o.level === "facts") return null;
  if (o.level === "probability" && o.p !== null) {
    if (o.p >= CFG.alert) return "high";
    if (o.p >= CFG.elevate) return "elev";
    if (o.p < CFG.clear) return "low";
    if (o.p < CFG.deelevate) return "deelev";
    return "mid";
  }
  if (o.band === "high") return "high";
  if (o.band === "low") return "low";
  return "mid";
}

const distinctFrom = (times: number[], t: number, kind: Obs["kind"], needGap: boolean) =>
  times.some((x) => (kind === "live" ? (needGap ? Math.abs(t - x) >= CFG.gapMin * 60_000 : x !== t) : x !== t));

export function stepFsm(m: FsmMemory, o: Obs): StepResult {
  const same = (action: string): StepResult => ({ next: m, action, transition: null, reason: null });
  if (o.kind === "none") return same("no_signal");
  const sig = signal(o);
  if (!sig) return same("no_signal");
  if (!o.newEvidence) return same("no_new_evidence");
  if (!o.fresh) return same("stale_hold");

  const n: FsmMemory = { ...m, highs: [...m.highs], lows: [...m.lows] };
  const go = (to: SubscriptionState, action: string, reason: string): StepResult => {
    const from = m.state;
    n.state = to;
    return { next: n, action, transition: `${from}→${to}`, reason };
  };

  const pVal = o.p ?? (o.band === "high" ? 1 : o.band === "low" ? 0 : 0.5);

  if (sig === "high" || sig === "elev") n.lows = [];
  if (sig === "low" || sig === "deelev") n.highs = [];

  switch (m.state) {
    case "watching":
    case "cleared":
      if (sig === "high" || sig === "elev") {
        if (sig === "high") n.highs.push(o.obsTime);
        return go("elevated", "transition", `p ≥ ${CFG.elevate}`);
      }
      return { next: n, action: "hold", transition: null, reason: null };
    case "elevated": {
      if (sig === "high") {
        const single = o.kind === "live" && o.p !== null && pVal >= CFG.single;
        const twice = distinctFrom(n.highs, o.obsTime, o.kind, true);
        if (single || twice) {
          const spaced = m.lastAlertAt === null || o.t - m.lastAlertAt >= CFG.spacingMin * 60_000;
          if (!spaced) {
            n.highs.push(o.obsTime);
            return { next: n, action: "rate_limited", transition: null, reason: "alerts at least 60 min apart" };
          }
          n.highs = [];
          if (m.alertsSent >= CFG.maxAlerts) return go("alerted", "suppressed_cap", "three-alert cap reached");
          n.alertsSent += 1;
          n.lastAlertAt = o.t;
          return go("alerted", "alert", single ? `p ≥ ${CFG.single} on one new, fresh live reading` : `p ≥ ${CFG.alert} on two distinct ${o.kind} observations`);
        }
        n.highs.push(o.obsTime);
        return { next: n, action: "hold", transition: null, reason: "waiting for a second distinct observation" };
      }
      if (sig === "low" || sig === "deelev") return go("watching", "transition", `p < ${CFG.deelevate}`);
      return { next: n, action: "hold", transition: null, reason: null };
    }
    case "alerted":
      if (sig === "low") {
        if (distinctFrom(n.lows, o.obsTime, o.kind, false)) {
          n.lows = [];
          return go("cleared", "all_clear", `p < ${CFG.clear} on two distinct observations`);
        }
        n.lows.push(o.obsTime);
        return { next: n, action: "hold", transition: null, reason: "first low reading; waiting for a second" };
      }
      return { next: n, action: "hold", transition: null, reason: null };
    default:
      return same("hold");
  }
}
