"use client";
import type { ReplayResponse } from "@/lib/contracts/replay";
import type { ReplaySnapshot } from "@/lib/replay/snapshot";
import { istStamp, humanAge, toMs } from "@/lib/time";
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
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-steel">Outcome, revealed at the end of the replay</p>
      <div className="mt-2 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <p className={cn("font-display text-2xl font-semibold", missed ? "text-disruption" : "text-reliable")}>{verdict}</p>
          <p className="mt-1 text-sm text-steel">
            Leg 1 arrived {istStamp(o.leg1_arrival)}; leg 2 left {istStamp(o.leg2_departure)}
            {o.leg2_departure_basis ? ` (${o.leg2_departure_basis.replaceAll("_", " ")})` : ""}. Margin after the {replay.journey.min_connection_min}-min minimum: {o.margin_min >= 0 ? "+" : ""}
            {Math.round(o.margin_min)} min.
          </p>
        </div>
        {lead !== null && (
          <div className="text-right">
            <p className="text-xs text-steel">First alert before leg 2&apos;s scheduled departure</p>
            <p className="font-display text-3xl font-semibold tabular">{humanAge(lead)}</p>
          </div>
        )}
      </div>
      {replay.synthetic && <p className="mt-3 text-[11px] text-signal">Synthetic sample: this outcome illustrates the screen, it is not a measured result.</p>}
    </section>
  );
}
