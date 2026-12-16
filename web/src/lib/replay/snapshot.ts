/**
 * snapshotAt(replay, τ): what the Replay Lab may show at playhead τ.
 *
 * The UI reads replays only through this function. It returns the latest frame with t ≤ τ and
 * the history of frames up to τ, and asserts that no frame carries a timestamp later than its own
 * t (V4: "Nothing with v_e > τ is readable; a unit test asserts it"). The outcome is visible only
 * on the final frame, once τ reaches the end of the window.
 */
import type { Frame, ReplayResponse } from "@/lib/contracts/replay";
import { toMs } from "@/lib/time";

export type ReplaySnapshot = {
  tau: number;
  frame: Frame | null;
  history: Frame[];
  ended: boolean;
};

export class ReplayLeakError extends Error {}

/** Throws when a frame contains anything that only became knowable after the frame's own t. */
export function assertFrameHonest(f: Frame, isLast: boolean) {
  const t = toMs(f.t);
  const late = (iso: string | null | undefined, what: string) => {
    if (iso && toMs(iso) > t) throw new ReplayLeakError(`Replay leak at ${f.t}: ${what} ${iso}`);
  };
  for (const o of f.observed) {
    late(o.received_at, "observed received_at");
    late(o.reported_at, "observed reported_at");
    late(o.event_time, "observed event_time");
  }
  for (const r of f.feed) {
    late(r.received_at, "feed received_at");
    late(r.reported_at, "feed reported_at");
  }
  if (f.fare) late(f.fare.prediction_time, "fare prediction_time");
  if (f.outcome && !isLast) throw new ReplayLeakError(`Replay leak at ${f.t}: outcome before the final frame`);
}

/** Validates a whole replay once on load: frames sorted, each honest. */
export function checkReplay(r: ReplayResponse): ReplayResponse {
  let prev = -Infinity;
  r.frames.forEach((f, i) => {
    const t = toMs(f.t);
    if (t < prev) throw new ReplayLeakError("Replay frames are not in time order");
    prev = t;
    assertFrameHonest(f, i === r.frames.length - 1);
  });
  return r;
}

/** Binary search for the last frame with t ≤ τ. */
export function frameIndexAt(frames: Frame[], tau: number): number {
  let lo = 0;
  let hi = frames.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (toMs(frames[mid].t) <= tau) {
      ans = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  return ans;
}

export function snapshotAt(r: ReplayResponse, tau: number): ReplaySnapshot {
  const i = frameIndexAt(r.frames, tau);
  const frame = i >= 0 ? r.frames[i] : null;
  const last = r.frames.length - 1;
  return { tau, frame, history: i >= 0 ? r.frames.slice(0, i + 1) : [], ended: i === last };
}

export function bounds(r: ReplayResponse): { start: number; end: number; step: number } {
  const start = r.window ? toMs(r.window.start) : toMs(r.frames[0].t);
  const end = r.window ? toMs(r.window.end) : toMs(r.frames[r.frames.length - 1].t);
  const step = (r.window?.step_min ?? 15) * 60_000;
  return { start, end, step };
}
