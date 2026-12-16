"use client";
import type { ReplayResponse } from "@/lib/contracts/replay";
import type { ReplaySnapshot } from "@/lib/replay/snapshot";
import { istTime, humanAge, toMs } from "@/lib/time";
import { cn } from "@/lib/utils";

/** Shown only once the playhead reaches the end: the true outcome is never revealed early. */
export function OutcomeCard({ replay, snap }: { replay: ReplayResponse; snap: ReplaySnapshot }) {
  const o = snap.frame!.outcome!;
  const firstAlert = snap.history.find((f) => f.alert.action === "alert");
  const leg2Sched = replay.stops?.find((s) => s.leg === 2 && s.station === replay.journey.change)?.sched_dep ?? replay.journey.connection_time;
  const lead = firstAlert && leg2Sched ? Math.round((toMs(leg2Sched) - toMs(firstAlert.t)) / 60_000) : null;
  const missed = o.connection === "missed";
  const verdict = missed ? (firstAlert ? "Missed, and FARE alerted in time" : "Missed without an alert") : firstAlert ? "Connected, but FARE alerted (false alarm)" : "Connected, no alert raised";
  return (
    <section aria-label="Outcome" className={cn("rounded-xl border p-5", missed ? "border-disruption/40 bg-disruption/[0.06]" : "border-reliable/40 bg-reliable/[0.06]")}>
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-steel">What actually happened</p>
      <div className="mt-2 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <p className={cn("font-display text-2xl font-semibold", missed ? "text-disruption" : "text-reliable")}>{verdict}</p>
          <p className="mt-1 text-sm text-steel">
            First train arrived {istTime(o.leg1_arrival)}, second left {istTime(o.leg2_departure)}.
          </p>
        </div>
        {lead !== null && (
          <div className="text-right">
            <p className="text-xs text-steel">Warned this long before the second train left</p>
            <p className="font-display text-3xl font-semibold tabular">{humanAge(lead)}</p>
          </div>
        )}
      </div>
      {replay.synthetic && <p className="mt-3 text-[11px] text-signal">Sample data, not a measured result.</p>}
    </section>
  );
}
