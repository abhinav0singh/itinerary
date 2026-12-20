import type { Health } from "@/lib/contracts";
import { humanAge, istStamp } from "@/lib/time";
import type { Lang } from "@/lib/i18n/dict";

export function feedAge(age: number | null | undefined, lang: Lang): string {
  const label = humanAge(age);
  if (lang === "en") return label;
  if (label === "unknown age") return "समय पता नहीं";
  if (label === "just now") return "अभी";
  return label.replace(/\bh\b/g, "घंटे").replace(/\bmin\b/g, "मिनट").replace(/\bdays\b/g, "दिन");
}

/** Plain words for the provider's last failure ("401 UNAUTHORIZED", "0 NETWORK", …). */
export function railradarReason(reason: string | null | undefined, lang: Lang = "en"): string | null {
  if (!reason) return null;
  const status = Number(reason.split(" ")[0]);
  if (status === 401 || status === 403) return lang === "hi" ? "पिछली जाँच में RailRadar ने API कुंजी स्वीकार नहीं की" : "RailRadar rejected the API key on the last attempt";
  if (status === 429) return lang === "hi" ? "RailRadar की अनुरोध सीमा पूरी हो गई" : "RailRadar is rate-limiting us";
  if (status === 0) return lang === "hi" ? "RailRadar से संपर्क नहीं हो पाया" : "RailRadar could not be reached";
  if (status >= 500) return lang === "hi" ? "RailRadar सेवा में दिक्कत है" : "RailRadar is having a problem";
  return null;
}

/**
 * Honest copy for the live running-status feed. Never invents an age: when no reading has
 * ever succeeded it says so, and an exhausted daily lookup quota is named as such.
 */
export function railradarMessage(rr: Health["feeds"]["railradar"], lang: Lang = "en"): string | null {
  if (rr.status === "ok") return null;
  const hi = lang === "hi";
  const q = rr.quota;
  const onDemandOut = q.used_ondemand >= q.limit_ondemand;
  const quotaOut = onDemandOut && q.used_scheduled >= q.limit_scheduled;
  const fallback = hi ? "उसी दिन के नतीजे एक दिन पहले वाले मॉडल से हैं; बढ़ते जोखिम की चेतावनी नहीं भेजी जाएगी।" : "Same-day results use the day-ahead model; no escalating alerts.";
  if (rr.status === "not_configured") return hi
    ? "लाइव ट्रेन की जानकारी अभी जुड़ी नहीं है। नतीजे समय-सारणी और एक दिन पहले वाले मॉडल पर आधारित हैं।"
    : "Live running status is not connected yet. Results use the timetable and the day-ahead model only.";
  const age = feedAge(rr.age_min, lang);
  const last = rr.last_success_at
    ? (hi ?       (rr.age_min == null || rr.age_min < 1 ? `पिछली जानकारी: ${age}` : `पिछली जानकारी ${age} पहले की है`) : (rr.age_min == null || rr.age_min < 1 ? `last reading: ${age}` : `last reading ${age} ago`))
    : hi ? "अभी तक कोई लाइव जानकारी नहीं मिली" : "no live reading received yet";
  if (rr.status === "stale") return hi ? `लाइव ट्रेन की जानकारी पुरानी है (${last})। ${fallback}` : `Live running data is stale (${last}). ${fallback}`;
  const reason = railradarReason(rr.last_failure_reason, lang);
  const why = reason && rr.last_failure_at ? `${reason} [${istStamp(rr.last_failure_at)}]` : reason;
  const quota = quotaOut
    ? (hi ? "आज की जाँच सीमा पूरी हो गई" : "today's lookup quota is used up")
    : onDemandOut ? (hi ? "आज तुरंत जाँच की सीमा पूरी हो गई" : "today's on-demand lookup limit is reached") : null;
  const parts = [last, why, quota].filter(Boolean).join("; ");
  return hi ? `लाइव ट्रेन की जानकारी उपलब्ध नहीं है (${parts})। ${fallback}` : `Live running data unavailable (${parts}). ${fallback}`;
}
