"use client";
import { Radio, CircleOff, Clock } from "lucide-react";
import type { Leg } from "@/lib/contracts";
import { LABEL_WORDING } from "@/lib/evidence";
import { humanAge, istStamp, istTime, signedMin } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { DelayRange } from "./delay-range";
import { Badge } from "@/components/ui/badge";

const AGE_BASIS: Record<string, string> = {
  since_report: "since the provider's report",
  since_received: "since received (provider gave no report time)",
  since_issued: "since issued",
  since_fetched: "since fetched",
  unknown: "",
};

const RUN: Record<string, { text: string; tone: "neutral" | "reliable" | "disruption" | "signal" }> = {
  scheduled: { text: "Scheduled", tone: "neutral" },
  running: { text: "Running", tone: "reliable" },
  cancelled: { text: "Reported cancelled", tone: "disruption" },
  diverted: { text: "Reported diverted", tone: "disruption" },
  unknown: { text: "Status unknown", tone: "signal" },
};

/** One leg: scheduled time, delay range at the change (R09), live reading with age (R06, R14). */
export function LegCard({ leg, budget }: { leg: Leg; budget?: number }) {
  const run = RUN[leg.run_status ?? "scheduled"];
  return (
    <section aria-label={`Leg ${leg.leg}`} className="rounded-xl border border-line bg-graphite p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">
            Leg {leg.leg} · {leg.from} → {leg.to}
          </p>
          <p className="mt-0.5 font-medium">
            <span className="font-mono text-signal">{leg.train}</span> {leg.train_name}
          </p>
        </div>
        <Badge tone={run.tone}>{run.text}</Badge>
      </div>
      <p className="mt-2 flex items-center gap-1.5 text-sm text-steel">
        <Clock className="size-3.5" aria-hidden /> Scheduled {leg.event} at {stationName(leg.at)}: <span className="text-winter tabular">{istStamp(leg.scheduled)}</span>
      </p>

      {leg.run_status === "cancelled" || leg.run_status === "diverted" ? (
        <p className="mt-3 text-sm text-steel">No delay estimate for a {leg.run_status} train. Check the alternatives.</p>
      ) : (
        <DelayRange className="mt-3" label={`Predicted ${leg.event} delay at ${leg.at}`} p10={leg.delay_p10} p50={leg.delay_p50} p90={leg.delay_p90} budget={budget} />
      )}

      <div className="mt-3 rounded-lg border border-line bg-obsidian/40 p-3 text-sm">
        {leg.live.reported_at ? (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Radio className={leg.live.fresh ? "size-4 text-reliable" : "size-4 text-signal"} aria-hidden />
            <span>
              Live: <span className="tabular">{signedMin(leg.live.delay_min)}</span>
              {leg.live.last_station && <> near {stationName(leg.live.last_station)}</>}
            </span>
            <span className={leg.live.fresh ? "text-reliable" : "text-signal"}>{leg.live.fresh ? "fresh" : "stale"}</span>
            <span className="w-full text-xs text-steel">
              {humanAge(leg.live.age_min)} {AGE_BASIS[leg.live.age_basis]}
              {leg.live.deadline_min ? ` · fresh up to ${leg.live.deadline_min} min at this distance` : ""} · reported {istTime(leg.live.reported_at)}
            </span>
          </div>
        ) : (
          <p className="flex items-center gap-2 text-steel">
            <CircleOff className="size-4" aria-hidden /> No live reading{leg.run_status === "scheduled" ? " yet: live data is used only on the day, within 12 h of the change" : ""}. Fog Mode never invents a position.
          </p>
        )}
      </div>

      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-steel">Evidence label</dt>
        <dd>{LABEL_WORDING[leg.label_quality]}</dd>
        <dt className="text-steel">Timetable</dt>
        <dd>
          {leg.timetable.verified ? "Verified from recent runs" : "Unverified (inferred schedule; not guaranteed)"} · version <span className="font-mono">{leg.timetable.version}</span>
          {leg.timetable.latest_observed_run && ` · last seen running ${leg.timetable.latest_observed_run}`}
        </dd>
      </dl>
    </section>
  );
}
