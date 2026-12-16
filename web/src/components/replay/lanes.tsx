"use client";
import { Eye, Radio, Cpu, CircleDashed, CheckCircle2, CloudOff } from "lucide-react";
import type { ReplayResponse } from "@/lib/contracts/replay";
import type { ReplaySnapshot } from "@/lib/replay/snapshot";
import { istTime, signedMin, humanAge, toMs } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { BAND_LABEL, BAND_TONE, toneClass, LEVEL_LABEL } from "@/lib/evidence";
import { DelayRange } from "@/components/journey/delay-range";
import { cn } from "@/lib/utils";

function LaneShell({ icon, title, source, tone, children }: { icon: React.ReactNode; title: string; source: string; tone: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className={cn("flex min-h-[340px] flex-col rounded-xl border bg-graphite", tone)}>
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h3 className="flex items-center gap-2 font-display text-sm font-semibold">
          {icon}
          {title}
        </h3>
        <span className="text-[11px] text-steel">{source}</span>
      </header>
      <div className="flex-1 p-4">{children}</div>
    </section>
  );
}

/** Observed lane: actual stop times, revealed only once the simulated feed has them by τ. */
export function ObservedLane({ replay, snap }: { replay: ReplayResponse; snap: ReplaySnapshot }) {
  const obs = snap.frame?.observed ?? [];
  const stops = replay.stops ?? [];
  const tau = snap.tau;
  return (
    <LaneShell icon={<Eye className="size-4 text-winter" aria-hidden />} title="Observed" source="Dataset actuals" tone="border-line">
      <ol className="relative space-y-0">
        {stops.map((s, i) => {
          const ev = s.sched_arr ? "arrival" : "departure";
          const sched = s.sched_arr ?? s.sched_dep;
          const o = obs.find((x) => x.leg === s.leg && x.station === s.station && x.event === ev) ?? obs.find((x) => x.leg === s.leg && x.station === s.station);
          const past = sched ? toMs(sched) <= tau : false;
          const newLeg = i > 0 && stops[i - 1].leg !== s.leg;
          return (
            <li key={`${s.leg}-${s.station}-${i}`} className={cn("grid grid-cols-[14px_1fr_auto] items-start gap-3 py-1.5", newLeg && "mt-2 border-t border-dashed border-line pt-3")}>
              <span className={cn("mt-1.5 size-2.5 rounded-full border", o ? "border-winter bg-winter" : past ? "border-steel/60 bg-transparent" : "border-line bg-graphite-2")} aria-hidden />
              <div className="min-w-0">
                <p className="truncate text-sm">
                  <span className="text-steel">L{s.leg}</span> {stationName(s.station)} <span className="text-steel">({s.station})</span>
                </p>
                <p className="text-[11px] text-steel tabular">
                  {ev === "arrival" ? "arr" : "dep"} sched. {istTime(sched)}
                </p>
              </div>
              <div className="text-right text-sm tabular">
                {o ? (
                  <>
                    <p className={cn(o.delay_min > 30 ? "text-disruption" : o.delay_min > 10 ? "text-medium" : "text-reliable")}>{istTime(o.event_time)}</p>
                    <p className="text-[11px] text-steel">{signedMin(o.delay_min)}</p>
                  </>
                ) : past ? (
                  <p className="flex items-center gap-1 text-[11px] text-steel">
                    <CircleDashed className="size-3" aria-hidden /> not yet reported
                  </p>
                ) : (
                  <p className="text-[11px] text-steel/60">—</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </LaneShell>
  );
}

/** Simulated feed lane: what a live feed would have shown at τ, with age and gaps (A5). */
export function FeedLane({ replay, snap }: { replay: ReplayResponse; snap: ReplaySnapshot }) {
  const feed = snap.frame?.feed ?? [];
  return (
    <LaneShell icon={<Radio className="size-4 text-fog" aria-hidden />} title="Simulated feed" source="Simulator: latency + missing reports" tone="border-fog/30">
      <div className="space-y-4">
        {replay.journey.legs.map((l) => {
          const f = feed.find((x) => x.leg === l.leg);
          return (
            <div key={l.leg} className="rounded-lg border border-line bg-obsidian/40 p-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm font-medium">
                  Leg {l.leg} · {l.train}
                </p>
                {f?.polled && <span className="rounded bg-fog/10 px-1.5 py-px text-[10px] text-fog">polled this tick</span>}
              </div>
              {f && f.reported_at ? (
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-sm">
                  <dt className="text-steel">Delay</dt>
                  <dd className="text-right tabular">{signedMin(f.delay_min)}</dd>
                  <dt className="text-steel">Last station</dt>
                  <dd className="text-right">{f.last_station ? stationName(f.last_station) : "—"}</dd>
                  <dt className="text-steel">Age</dt>
                  <dd className="text-right tabular">
                    {humanAge(f.age_min)} <span className="text-[11px] text-steel">{f.age_basis === "since_report" ? "since report" : f.age_basis === "since_received" ? "since received" : ""}</span>
                  </dd>
                  <dt className="text-steel">Received</dt>
                  <dd className="text-right tabular">{f.received_at ? istTime(f.received_at) : "not fetched"}</dd>
                  <dt className="text-steel">Status</dt>
                  <dd className="text-right">
                    {f.fresh ? (
                      <span className="inline-flex items-center gap-1 text-reliable">
                        <CheckCircle2 className="size-3.5" aria-hidden /> fresh
                      </span>
                    ) : (
                      <span className="text-signal">stale</span>
                    )}
                  </dd>
                </dl>
              ) : (
                <p className="mt-2 flex items-center gap-2 text-sm text-steel">
                  <CloudOff className="size-4" aria-hidden /> No reading yet{f && !f.polled ? " (not polled at this horizon)" : ""}
                </p>
              )}
              {f && f.missing_reports > 0 && (
                <p className="mt-2 text-[11px] text-signal">
                  {f.missing_reports} stop{f.missing_reports > 1 ? "s" : ""} never reported by the feed
                </p>
              )}
            </div>
          );
        })}
        <p className="text-[11px] leading-relaxed text-steel">
          Polling follows the A4 policy: none beyond 12 h, then every 120, 45 and 15 min as the change approaches. Readings older than their hard deadline count as stale and cannot escalate an alert.
        </p>
      </div>
    </LaneShell>
  );
}

/** FARE lane: the evaluation in force at τ. */
export function FareLane({ replay, snap }: { replay: ReplayResponse; snap: ReplaySnapshot }) {
  const fare = snap.frame?.fare ?? null;
  const slack = replay.journey.scheduled_slack_min;
  const mct = replay.journey.min_connection_min;
  return (
    <LaneShell icon={<Cpu className="size-4 text-signal" aria-hidden />} title="FARE prediction" source={replay.model_version ?? "model output"} tone="border-signal/30">
      {!fare ? (
        <p className="text-sm text-steel">
          {snap.frame?.phase === "after_connection" ? "The connection time has passed; the model lane stops here. Observations continue to arrival." : "No evaluation yet at this point in the replay (beyond the 48 h forecast horizon)."}
        </p>
      ) : (
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-steel">{LEVEL_LABEL[fare.evidence_level]} · {fare.horizon}</p>
              {fare.evidence_level === "probability" && fare.miss_probability !== null ? (
                <p className={cn("font-display text-4xl font-semibold tabular", fare.risk_band ? toneClass[BAND_TONE[fare.risk_band]].text : "")}>{Math.round(fare.miss_probability * 100)}%</p>
              ) : fare.risk_band ? (
                <p className={cn("font-display text-3xl font-semibold", toneClass[BAND_TONE[fare.risk_band]].text)}>{BAND_LABEL[fare.risk_band]}</p>
              ) : (
                <p className="font-display text-2xl">Facts only</p>
              )}
              <p className="text-xs text-steel">{fare.evidence_level === "probability" ? "chance of missing the connection" : "no percentage at this evidence level"}</p>
            </div>
            <span className={cn("rounded px-1.5 py-0.5 text-[10px] font-medium", fare.new_evidence ? "bg-reliable/15 text-reliable" : "bg-graphite-2 text-steel")}>
              {fare.new_evidence ? "new evidence" : "no new evidence"}
            </span>
          </div>
          {fare.legs.map((l) => (
            <DelayRange
              key={l.leg}
              label={l.leg === 1 ? `Leg 1 arrival at ${replay.journey.change}` : `Leg 2 departure from ${replay.journey.change}`}
              p10={l.delay_p10}
              p50={l.delay_p50}
              p90={l.delay_p90}
              budget={l.leg === 1 ? slack - mct : undefined}
            />
          ))}
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
            <dt className="text-steel">Computed at</dt>
            <dd className="text-right tabular">{istTime(fare.prediction_time)} IST</dd>
            <dt className="text-steel">Forecast age</dt>
            <dd className="text-right tabular">{humanAge(fare.forecast_age_min)}</dd>
            <dt className="text-steel">Evidence key</dt>
            <dd className="truncate text-right font-mono text-[11px] text-steel">{fare.evidence_key}</dd>
          </dl>
          {fare.warnings?.includes("placeholder_model") && <p className="text-[11px] text-signal">Placeholder model output in this sample, not FARE.</p>}
        </div>
      )}
    </LaneShell>
  );
}
