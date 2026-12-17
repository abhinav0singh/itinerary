"use client";
import { Radio, CircleOff, Clock } from "lucide-react";
import type { Leg } from "@/lib/contracts";
import { LABEL_WORDING } from "@/lib/evidence";
import { humanAge, istStamp, istTime, signedMin } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { DelayRange } from "./delay-range";
import { Badge } from "@/components/ui/badge";
import { More } from "@/components/ui/misc";
import Paper from "@mui/material/Paper";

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
export function LegCard({ leg, budget, factsOnly }: { leg: Leg; budget?: number; factsOnly?: boolean }) {
  const run = RUN[leg.run_status ?? "scheduled"];
  return (
    <Paper component="section" variant="outlined" aria-label={`Leg ${leg.leg}`} className="rounded-2xl border border-line bg-graphite p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">
            {leg.from} → {leg.to}
          </p>
          <p className="mt-0.5 font-medium">
            <span className="font-mono text-signal">{leg.train}</span> {leg.train_name}
          </p>
        </div>
        <Badge tone={run.tone}>{run.text}</Badge>
      </div>
      <p className="mt-1 flex items-center gap-1.5 text-sm text-steel">
        <Clock className="size-3.5" aria-hidden /> {leg.event === "arrival" ? "Arrives" : "Leaves"} {stationName(leg.at)} <span className="text-winter tabular">{istStamp(leg.scheduled)}</span>
      </p>

      {leg.run_status === "cancelled" || leg.run_status === "diverted" ? (
        <p className="mt-3 text-sm text-steel">No delay estimate for a {leg.run_status} train. See alternatives.</p>
      ) : factsOnly ? null : (
        <DelayRange className="mt-3" label="Likely delay" p10={leg.delay_p10} p50={leg.delay_p50} p90={leg.delay_p90} budget={budget} />
      )}

      <p className="mt-3 flex flex-wrap items-center gap-x-2 text-sm">
        {leg.live.reported_at ? (
          <>
            <Radio className={leg.live.fresh ? "size-4 text-reliable" : "size-4 text-signal"} aria-hidden />
            Live <span className="tabular">{signedMin(leg.live.delay_min)}</span>
            {leg.live.last_station && <span className="text-steel">near {stationName(leg.live.last_station)}</span>}
            <span className={leg.live.fresh ? "text-reliable" : "text-signal"}>· {humanAge(leg.live.age_min)}</span>
          </>
        ) : (
          <span className="flex items-center gap-2 text-steel">
            <CircleOff className="size-4" aria-hidden /> No live data yet
          </span>
        )}
      </p>

      <More className="mt-3">
        {leg.live.reported_at ? (
          <p>
            Live reading {humanAge(leg.live.age_min)} {AGE_BASIS[leg.live.age_basis]}, reported {istTime(leg.live.reported_at)}
            {leg.live.deadline_min ? `. Counts as fresh for ${leg.live.deadline_min} min at this distance.` : "."}
          </p>
        ) : (
          <p>Live data is used only on the travel day. Fog Mode never invents a position.</p>
        )}
        <p>{LABEL_WORDING[leg.label_quality]}.</p>
        <p>
          Timetable {leg.timetable.verified ? "verified" : "unverified (not guaranteed)"}, version <span className="font-mono">{leg.timetable.version}</span>
          {leg.timetable.latest_observed_run && `, last seen running ${leg.timetable.latest_observed_run}`}.
        </p>
      </More>
    </Paper>
  );
}
