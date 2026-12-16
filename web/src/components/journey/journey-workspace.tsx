"use client";
/**
 * Journey Intelligence (R05–R10, R14–R16, E01–E05, E09–E11). Map-first workspace with a contextual
 * right panel and a chronological timeline. Every result states its evidence level and data ages.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { RefreshCw, ArrowRight, BellPlus, CloudFog, Languages, Map as MapIcon, Route } from "lucide-react";
import { api } from "@/lib/api";
import type { RiskResponse } from "@/lib/contracts";
import { useJourney } from "@/lib/store";
import { useCorridor } from "@/hooks/use-corridor";
import { errorCopy } from "@/lib/api/errors";
import { WARNING_TEXT, BAND_LABEL } from "@/lib/evidence";
import { humanAge, istStamp, istTime, istDay, toMs } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel } from "@/components/ui/misc";
import { Badge } from "@/components/ui/badge";
import { CorridorMap, type MapLeg } from "@/components/map/corridor-map";
import { EvidenceCard } from "./evidence-card";
import { LegCard } from "./leg-card";
import { SubscribeDialog } from "./subscribe-dialog";
import { Explanation } from "./explanation";
import { SyntheticTag } from "@/components/shell/data-source-badge";
import { cn } from "@/lib/utils";

export function JourneyWorkspace() {
  const { submitted, setRisk } = useJourney();
  const { corridor } = useCorridor();
  const [risk, setLocal] = useState<RiskResponse | null>(null);
  const [prev, setPrev] = useState<RiskResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [subOpen, setSubOpen] = useState(false);
  const [receivedAt, setReceivedAt] = useState<string | null>(null);

  const run = useCallback(async () => {
    if (!submitted) return;
    setLoading(true);
    setError(null);
    try {
      const r = await api.risk(submitted);
      setLocal((old) => {
        setPrev(old);
        return r.data;
      });
      setRisk(r.data);
      setReceivedAt(r.receivedAt);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [submitted, setRisk]);

  useEffect(() => {
    run();
  }, [run]);

  const legs: MapLeg[] = useMemo(() => {
    if (!corridor || !submitted) return [];
    const seg = (num: string, a: string, b: string): string[] => {
      const t = corridor.trains.find((x) => x.number === num);
      if (!t) return [a, b];
      const i = t.stops.findIndex((s) => s.station === a);
      const j = t.stops.findIndex((s) => s.station === b);
      return i >= 0 && j > i ? t.stops.slice(i, j + 1).map((s) => s.station) : [a, b];
    };
    return [
      { codes: seg(submitted.leg1_train, submitted.from, submitted.change), tone: "leg1" },
      { codes: seg(submitted.leg2_train, submitted.change, submitted.to), tone: "leg2" },
    ];
  }, [corridor, submitted]);

  if (!submitted)
    return (
      <div className="mx-auto max-w-xl p-6 text-center">
        <Route className="mx-auto size-10 text-steel" aria-hidden />
        <h2 className="mt-3 font-display text-xl font-semibold">No journey yet</h2>
        <p className="mt-1 text-sm text-steel">Plan a two-train journey to see its connection risk, delays, weather and alternatives. Or explore a past fog night in the Replay Lab.</p>
        <div className="mt-4 flex justify-center gap-2">
          <Button asChild>
            <Link href="/plan">Plan a journey</Link>
          </Button>
          <Button asChild variant="secondary">
            <Link href="/replay">Open Replay Lab</Link>
          </Button>
        </div>
      </div>
    );

  const changed = prev && risk ? diffEvidence(prev, risk) : null;
  const fogAt = risk?.fog_risk ? [{ code: submitted.change, band: risk.fog_risk.band }] : [];
  const budget = risk ? risk.scheduled_slack_min - (risk.min_connection_min ?? 30) : undefined;

  return (
    <div className="grid min-h-[calc(100dvh-56px)] lg:grid-cols-[minmax(0,1fr)_440px] xl:grid-cols-[minmax(0,1fr)_480px]">
      {/* Map: collapsible on small screens (R17) */}
      <div className="relative border-b border-line lg:border-b-0 lg:border-r">
        <details className="group lg:hidden" open>
          <summary className="flex cursor-pointer items-center gap-2 px-4 py-2.5 text-sm text-steel">
            <MapIcon className="size-4" aria-hidden /> Route map <span className="ml-auto text-xs group-open:hidden">show</span>
            <span className="ml-auto hidden text-xs group-open:inline">hide</span>
          </summary>
          <div className="aspect-[16/10] bg-obsidian">{corridor && <CorridorMap stations={corridor.stations} legs={legs} transfer={submitted.change} fogAt={fogAt} selected={selected} onSelect={setSelected} />}</div>
        </details>
        <div className="sticky top-14 hidden h-[calc(100dvh-56px)] flex-col lg:flex">
          <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
            <div className="min-w-0">
              <p className="truncate font-display text-lg font-semibold">
                {stationName(submitted.from)} → {stationName(submitted.change)} → {stationName(submitted.to)}
              </p>
              <p className="text-xs text-steel">
                Boarding {submitted.date} · trains {submitted.leg1_train} and {submitted.leg2_train}
              </p>
            </div>
            <MapLegend />
          </div>
          <div className="relative min-h-0 flex-1 bg-obsidian p-4">
            {corridor ? <CorridorMap stations={corridor.stations} legs={legs} transfer={submitted.change} fogAt={fogAt} selected={selected} onSelect={setSelected} /> : <Skeleton className="h-full" />}
            {selected && corridor && <StationPopover code={selected} risk={risk} onClose={() => setSelected(null)} />}
          </div>
          {risk && <Timeline risk={risk} />}
        </div>
      </div>

      {/* Contextual panel */}
      <aside aria-label="Journey details" className="flex flex-col gap-4 p-4 lg:p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SectionLabel>Journey intelligence</SectionLabel>
            <SyntheticTag />
          </div>
          <Button variant="ghost" size="sm" onClick={run} disabled={loading} aria-label="Refresh result">
            <RefreshCw className={cn(loading && "animate-spin")} /> Refresh
          </Button>
        </div>

        {receivedAt && risk && !loading && (
          <p className="-mt-2 text-xs text-steel" aria-live="polite">
            Checked {istStamp(receivedAt)}.{" "}
            {changed === null ? "" : changed.length ? `New evidence since the last check: ${changed.join(", ")}.` : "No new evidence since the last check; the result reuses the same cached inputs."}
          </p>
        )}

        {loading && !risk && (
          <div className="space-y-3" aria-busy>
            <Skeleton className="h-40" />
            <Skeleton className="h-28" />
            <Skeleton className="h-52" />
          </div>
        )}

        {error ? (
          <Callout
            tone="error"
            title={errorCopy(error).title}
            action={
              <div className="flex gap-2">
                {errorCopy(error).retry && <Button size="sm" variant="secondary" onClick={run}>Retry</Button>}
                <Button size="sm" variant="ghost" asChild>
                  <Link href="/plan">Edit journey</Link>
                </Button>
              </div>
            }
          >
            {errorCopy(error).body}
          </Callout>
        ) : null}

        {risk && (
          <>
            <EvidenceCard r={risk} />
            <TransferCard r={risk} />
            <Warnings r={risk} />
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button className="flex-1" onClick={() => setSubOpen(true)}>
                <BellPlus /> Watch this journey
              </Button>
              <Button className="flex-1" variant="secondary" asChild>
                <Link href="/compare">
                  Compare alternatives <ArrowRight />
                </Link>
              </Button>
            </div>
            {risk.legs.map((l) => (
              <LegCard key={l.leg} leg={l} budget={l.leg === 1 ? budget : undefined} />
            ))}
            <FogCard r={risk} />
            <Explanation req={submitted} risk={risk} />
            <AlternativesPreview r={risk} />
            <div className="lg:hidden">
              <Timeline risk={risk} />
            </div>
          </>
        )}
      </aside>
      <SubscribeDialog open={subOpen} onOpenChange={setSubOpen} journey={submitted} />
    </div>
  );
}

function diffEvidence(a: RiskResponse, b: RiskResponse): string[] {
  const out: string[] = [];
  b.legs.forEach((l, i) => {
    if (l.live.reported_at && l.live.reported_at !== a.legs[i]?.live.reported_at) out.push(`new live reading for ${l.train}`);
  });
  if (b.fog_risk?.forecast_fetched_at && b.fog_risk.forecast_fetched_at !== a.fog_risk?.forecast_fetched_at) out.push("new forecast");
  if (a.model_version !== b.model_version) out.push("model updated");
  return out;
}

function MapLegend() {
  return (
    <ul className="flex shrink-0 items-center gap-3 text-[11px] text-steel">
      <li className="flex items-center gap-1.5"><span className="h-1 w-4 rounded bg-winter" />Leg 1</li>
      <li className="flex items-center gap-1.5"><span className="h-1 w-4 rounded bg-signal" />Leg 2</li>
      <li className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-fog/50" />Fog risk (proxy)</li>
    </ul>
  );
}

function TransferCard({ r }: { r: RiskResponse }) {
  const mct = r.min_connection_min ?? 30;
  const leg1 = r.legs[0];
  const est = leg1.delay_p50 !== null ? r.scheduled_slack_min - leg1.delay_p50 : null;
  return (
    <section aria-label="Transfer window" className="rounded-xl border border-line bg-graphite p-4">
      <SectionLabel>Transfer window at {stationName(leg1.at)}</SectionLabel>
      <div className="mt-3 grid grid-cols-3 gap-3 text-center">
        <div>
          <p className="font-display text-2xl font-semibold tabular">{r.scheduled_slack_min}<span className="text-sm text-steel"> min</span></p>
          <p className="text-[11px] text-steel">scheduled slack</p>
        </div>
        <div>
          <p className="font-display text-2xl font-semibold tabular">{mct}<span className="text-sm text-steel"> min</span></p>
          <p className="text-[11px] text-steel">minimum to change</p>
        </div>
        <div>
          <p className={cn("font-display text-2xl font-semibold tabular", est !== null && est < mct ? "text-disruption" : "")}>{est !== null ? est : "—"}<span className="text-sm text-steel">{est !== null ? " min" : ""}</span></p>
          <p className="text-[11px] text-steel">{est !== null ? "estimated left (median)" : "estimate not supported"}</p>
        </div>
      </div>
    </section>
  );
}

function Warnings({ r }: { r: RiskResponse }) {
  const ws = r.warnings.filter((w) => w !== "cancellation_not_modelled");
  return (
    <ul className="space-y-1.5 text-xs text-steel">
      {ws.map((w) => (
        <li key={w} className="flex gap-2 rounded-md border border-signal/25 bg-signal/[0.05] px-2.5 py-1.5 text-winter/90">
          <span className="text-signal">!</span>
          {WARNING_TEXT[w] ?? w.replaceAll("_", " ")}
        </li>
      ))}
      <li className="px-1">{WARNING_TEXT.cancellation_not_modelled}</li>
    </ul>
  );
}

function FogCard({ r }: { r: RiskResponse }) {
  const f = r.fog_risk;
  return (
    <section aria-label="Fog risk" className="rounded-xl border border-fog/30 bg-fog/[0.04] p-4">
      <div className="flex items-center justify-between">
        <p className="flex items-center gap-2 font-display text-sm font-semibold">
          <CloudFog className="size-4 text-fog" aria-hidden /> Fog risk
        </p>
        {f && <Badge tone={f.freshness === "aging" ? "signal" : "fog"}>{f.freshness === "aging" ? "forecast aging" : "forecast fresh"}</Badge>}
      </div>
      {f ? (
        <>
          <p className="mt-2 text-sm">
            <span className="font-semibold">{BAND_LABEL[f.band].replace(" risk", "")}</span> (estimated from forecast humidity and wind){f.driver ? `, driven by ${f.driver}` : ""}.
          </p>
          <p className="mt-1 text-xs text-steel">
            This is a proxy for the chance that visibility drops below 1 km overnight. It is not a visibility forecast. Forecast {humanAge(f.age_min)} old ({f.age_basis === "since_issued" ? "since issued" : "since fetched"}).
          </p>
        </>
      ) : (
        <p className="mt-2 text-sm text-steel">Fog risk is not shown: the forecast is unavailable or the fog proxy did not pass its validation gate. Predictions use the no-weather model.</p>
      )}
    </section>
  );
}

function AlternativesPreview({ r }: { r: RiskResponse }) {
  return (
    <section aria-label="Alternatives" className="rounded-xl border border-line bg-graphite p-4">
      <div className="flex items-center justify-between">
        <SectionLabel>Alternatives from {r.legs[1].from}</SectionLabel>
        <Link href="/compare" className="text-xs text-signal hover:underline">
          Compare all
        </Link>
      </div>
      {r.alternatives.length === 0 ? (
        <p className="mt-2 text-sm text-steel">No timetable-supported alternatives within 12 hours of your arrival.</p>
      ) : (
        <ul className="mt-2 divide-y divide-line">
          {r.alternatives.slice(0, 3).map((a) => (
            <li key={a.leg2_train + a.depart} className="flex items-center justify-between gap-2 py-2 text-sm">
              <span>
                <span className="font-mono text-signal">{a.leg2_train}</span> {a.train_name}
                <span className="block text-xs text-steel">
                  dep {istTime(a.depart)} {istDay(a.depart)} · {a.slack_min} min to change
                </span>
              </span>
              <span className="text-right text-xs">{a.risk_band ? BAND_LABEL[a.risk_band] : <span className="text-steel">Risk unknown</span>}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-[11px] text-steel">Seat availability not checked.</p>
    </section>
  );
}

function StationPopover({ code, risk, onClose }: { code: string; risk: RiskResponse | null; onClose: () => void }) {
  const legsHere = risk?.legs.filter((l) => l.at === code || l.from === code || l.to === code) ?? [];
  return (
    <div className="absolute bottom-4 left-4 max-w-sm rounded-xl border border-line bg-graphite/95 p-4 shadow-xl backdrop-blur" role="dialog" aria-label={`${stationName(code)} details`}>
      <div className="flex items-start justify-between gap-3">
        <p className="font-display font-semibold">
          {stationName(code)} <span className="font-mono text-xs text-steel">{code}</span>
        </p>
        <button onClick={onClose} className="text-xs text-steel hover:text-winter">
          Close
        </button>
      </div>
      {legsHere.length ? (
        <ul className="mt-2 space-y-1 text-sm">
          {legsHere.map((l) => (
            <li key={l.leg}>
              Leg {l.leg} ({l.train}) {l.at === code ? `${l.event} sched. ${istTime(l.scheduled)}` : l.from === code ? "boards here" : "ends here"}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-sm text-steel">Not a stop on your selected legs.</p>
      )}
      {risk?.fog_risk && code === risk.legs[0].at && <p className="mt-2 text-xs text-fog">Fog risk proxy here: {risk.fog_risk.band}</p>}
    </div>
  );
}

/** Chronological timeline (E09): scheduled, reported and predicted events, with day changes. */
function Timeline({ risk }: { risk: RiskResponse }) {
  type Ev = { t: string; kind: "scheduled" | "reported" | "predicted"; text: string };
  const ev: Ev[] = [];
  for (const l of risk.legs) {
    ev.push({ t: l.scheduled, kind: "scheduled", text: `Leg ${l.leg} ${l.train} ${l.event} at ${l.at}` });
    if (l.delay_p50 !== null) ev.push({ t: new Date(toMs(l.scheduled) + l.delay_p50 * 60_000).toISOString(), kind: "predicted", text: `Leg ${l.leg} ${l.event} at ${l.at} (median, range ${l.delay_p10}–${l.delay_p90} min)` });
    if (l.live.reported_at) ev.push({ t: l.live.reported_at, kind: "reported", text: `${l.train} reported ${l.live.delay_min ?? "?"} min late${l.live.last_station ? ` near ${stationName(l.live.last_station)}` : ""}` });
  }
  ev.sort((a, b) => toMs(a.t) - toMs(b.t));
  const tone = { scheduled: "border-winter", reported: "border-reliable bg-reliable", predicted: "border-signal border-dashed" };
  let lastDay = "";
  return (
    <section aria-label="Journey timeline" className="border-t border-line bg-graphite/60 px-5 py-3">
      <div className="flex items-center justify-between">
        <SectionLabel>Timeline</SectionLabel>
        <ul className="flex gap-3 text-[11px] text-steel">
          <li>○ scheduled</li>
          <li className="text-reliable">● reported</li>
          <li className="text-signal">◌ predicted</li>
        </ul>
      </div>
      <ol className="mt-2 flex gap-4 overflow-x-auto pb-1">
        {ev.map((e, i) => {
          const day = istDay(e.t);
          const newDay = day !== lastDay;
          lastDay = day;
          return (
            <li key={i} className="min-w-[150px] shrink-0">
              {newDay && <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-signal">{day}</p>}
              <div className="flex items-start gap-2">
                <span className={cn("mt-1 size-2.5 shrink-0 rounded-full border-2", tone[e.kind])} aria-hidden />
                <div>
                  <p className="text-sm tabular">{istTime(e.t)}</p>
                  <p className="text-[11px] leading-snug text-steel">
                    <span className="sr-only">{e.kind}: </span>
                    {e.text}
                  </p>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
