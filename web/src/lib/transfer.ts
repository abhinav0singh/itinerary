/**
 * Minutes likely left to change trains. Train 1 arriving late eats into the planned gap;
 * train 2 leaving late gives some of it back, so both medians count. Null when either
 * train has no delay estimate (we never fill a missing value in).
 */
export function likelyMinutesLeft(
  scheduledSlackMin: number,
  leg1DelayP50: number | null | undefined,
  leg2DelayP50: number | null | undefined,
): number | null {
  if (leg1DelayP50 == null || leg2DelayP50 == null) return null;
  return Math.round(scheduledSlackMin - leg1DelayP50 + leg2DelayP50);
}
