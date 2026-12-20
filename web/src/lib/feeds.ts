import type { Health } from "@/lib/contracts";
import { humanAge } from "@/lib/time";

/** Plain words for the provider's last failure ("401 UNAUTHORIZED", "0 NETWORK", …). */
export function railradarReason(reason: string | null | undefined): string | null {
  if (!reason) return null;
  const status = Number(reason.split(" ")[0]);
  if (status === 401 || status === 403) return "RailRadar rejected the API key";
  if (status === 429) return "RailRadar is rate-limiting us";
  if (status === 0) return "RailRadar could not be reached";
  if (status >= 500) return "RailRadar is having a problem";
  return null;
}

/**
 * Honest copy for the live running-status feed. Never invents an age: when no reading has
 * ever succeeded it says so, and an exhausted daily lookup quota is named as such.
 */
export function railradarMessage(rr: Health["feeds"]["railradar"]): string | null {
  const q = rr.quota;
  const quotaOut = q.used_ondemand >= q.limit_ondemand && q.used_scheduled >= q.limit_scheduled;
  const fallback = "Same-day results use the day-ahead model; no escalating alerts.";
  if (rr.status === "ok") return null;
  if (rr.status === "not_configured") return "Live running status is not connected yet. Results use the timetable and the day-ahead model only.";
  const last = rr.last_success_at ? `last reading ${humanAge(rr.age_min)} ago` : "no live reading received yet";
  if (rr.status === "stale") return `Live running data is stale (${last}). ${fallback}`;
  const why = railradarReason(rr.last_failure_reason);
  const parts = [last, why, quotaOut ? "today's lookup quota is used up" : null].filter(Boolean).join("; ");
  return `Live running data unavailable (${parts}). ${fallback}`;
}
