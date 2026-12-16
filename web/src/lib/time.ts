/**
 * Time helpers. Everything is stored as ISO 8601 with offset (UTC) and shown in IST (V4.1 A5).
 */
const IST = "Asia/Kolkata";

const fmtTime = new Intl.DateTimeFormat("en-IN", { timeZone: IST, hour: "2-digit", minute: "2-digit", hour12: false });
const fmtDay = new Intl.DateTimeFormat("en-IN", { timeZone: IST, day: "numeric", month: "short" });
const fmtDayLong = new Intl.DateTimeFormat("en-IN", { timeZone: IST, weekday: "short", day: "numeric", month: "short", year: "numeric" });

export const toMs = (iso: string) => new Date(iso).getTime();

export function istTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return fmtTime.format(new Date(iso));
}
export function istDay(iso: string | null | undefined): string {
  if (!iso) return "—";
  return fmtDay.format(new Date(iso));
}
export function istDateLong(iso: string | null | undefined): string {
  if (!iso) return "—";
  return fmtDayLong.format(new Date(iso));
}
/** "21:30 IST, 18 Dec" */
export function istStamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  return `${istTime(iso)} IST, ${istDay(iso)}`;
}

/** Calendar date (YYYY-MM-DD) in IST for a timestamp. */
export function istDateKey(ms: number): string {
  const p = new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
  return p;
}

/** Build an ISO timestamp from an IST calendar date + "HH:MM" + day offset (midnight rollover, A7). */
export function istToIso(date: string, hhmm: string, dayOffset = 0): string {
  const [y, m, d] = date.split("-").map(Number);
  const [hh, mm] = hhmm.split(":").map(Number);
  // IST = UTC+05:30, no DST.
  const ms = Date.UTC(y, m - 1, d + dayOffset, hh, mm) - 330 * 60_000;
  return new Date(ms).toISOString();
}

/** Weekday for an IST date string, 0 = Monday … 6 = Sunday. */
export function weekdayMon0(date: string): number {
  const [y, m, d] = date.split("-").map(Number);
  const js = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); // 0 = Sunday
  return (js + 6) % 7;
}

export function minutesBetween(aIso: string, bIso: string): number {
  return Math.round((toMs(bIso) - toMs(aIso)) / 60_000);
}

export function humanAge(min: number | null | undefined): string {
  if (min === null || min === undefined) return "unknown age";
  if (min < 1) return "just now";
  if (min < 60) return `${Math.round(min)} min`;
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  if (h < 48) return m ? `${h} h ${m} min` : `${h} h`;
  return `${Math.round(h / 24)} days`;
}

export function signedMin(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  if (n === 0) return "on time";
  return n > 0 ? `+${Math.round(n)} min` : `${Math.round(n)} min`;
}

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
