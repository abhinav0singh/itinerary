"use client";
/**
 * Journey Intelligence (R05–R10, R14–R16, E01–E05, E09–E11). Map-first workspace with a contextual
 * right panel and a chronological timeline. Every result states its evidence level and data ages.
 */
import { likelyMinutesLeft } from "@/lib/transfer";
import { useT } from "@/lib/i18n";
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { RefreshCw, ArrowRight, BellPlus, CloudFog, Map as MapIcon, Route } from "lucide-react";
import { api } from "@/lib/api";
import type { RiskResponse } from "@/lib/contracts";
import { useJourney } from "@/lib/store";
import { useCorridor } from "@/hooks/use-corridor";
import { errorCopy } from "@/lib/api/errors";
import { WARNING_TEXT, BAND_LABEL } from "@/lib/evidence";
import { humanAge, istStamp, istTime, istDay, toMs } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel, More } from "@/components/ui/misc";
import { Badge } from "@/components/ui/badge";
import type { MapLeg } from "@/components/map/corridor-map";
import { EvidenceCard } from "./evidence-card";
import { LegCard } from "./leg-card";
import { SubscribeDialog } from "./subscribe-dialog";
import { Explanation } from "./explanation";
import { SyntheticTag } from "@/components/shell/data-source-badge";
import { cn } from "@/lib/utils";

const CorridorMap = dynamic(() => import("@/components/map/corridor-map").then((m) => m.CorridorMap), { ssr: false, loading: () => <div className="h-full animate-pulse rounded-2xl bg-graphite" /> });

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
              <p className="text-xs text-steel">{new Date(`${submitted.date}T12:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })} <span className="mx-1 text-white/20">·</span> 2 trains <span className="mx-1 text-white/20">·</span> change at {stationName(submitted.change)}</p>
            </div>
            <div className="hidden shrink-0 items-center gap-3 text-[10px] text-steel sm:flex"><span className="flex items-center gap-1.5"><i className="h-0.5 w-4 rounded bg-winter" />First train</span><span className="flex items-center gap-1.5"><i className="h-0.5 w-4 rounded bg-signal" />Connection</span></div>
          </div>
          <div className="relative min-h-0 flex-1 bg-obsidian p-3">
            {corridor ? <CorridorMap stations={corridor.stations} legs={legs} transfer={submitted.change} fogAt={fogAt} selected={selected} onSelect={setSelected} /> : <Skeleton className="h-full" />}
            {selected && corridor && <StationPopover code={selected} risk={risk} onClose={() => setSelected(null)} />}
          </div>
        </div>
      </div>

      {/* Contextual panel */}
      <aside aria-label="Journey details" className="flex flex-col gap-3 p-4 lg:p-5">
        <div className="flex items-center justify-between gap-2">
          <p className="flex items-center gap-2 text-xs text-steel" aria-live="polite">
            <SyntheticTag />
            {receivedAt && risk && !loading && <>Updated {istStamp(receivedAt)}{changed?.length ? ` · new ${changed.join(", ")}` : ""}</>}
          </p>
          <Button variant="ghost" size="sm" onClick={run} disabled={loading} aria-label="Refresh result">
            <RefreshCw className={cn(loading && "animate-spin")} /> Refresh
          </Button>
        </div>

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
            <TrainAtAGlance r={risk} />
            <details className="group rounded-2xl border border-line bg-graphite/65">
              <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3 text-sm font-medium marker:hidden [&::-webkit-details-marker]:hidden">
                <span className="grid size-7 place-items-center rounded-full bg-white/5 text-signal"><Route className="size-4" /></span>
                More journey detail <span className="text-xs font-normal text-steel">live data, fog, timetable</span>
                <span className="ml-auto text-steel transition-transform group-open:rotate-180">⌄</span>
              </summary>
              <div className="space-y-3 border-t border-line p-3">
                <Warnings r={risk} />
                {risk.legs.map((l) => <LegCard key={l.leg} leg={l} budget={l.leg === 1 ? budget : undefined} factsOnly={risk.evidence_level === "facts"} />)}
                <FogCard r={risk} />
                <Explanation req={submitted} risk={risk} />
                <AlternativesPreview r={risk} />
                <Timeline risk={risk} />
              </div>
            </details>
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

function TrainAtAGlance({ r }: { r: RiskResponse }) {
  return (
    <section aria-label="Your trains" className="overflow-hidden rounded-2xl border border-line bg-graphite">
      <div className="flex items-center justify-between px-4 py-3">
        <SectionLabel>Your trains</SectionLabel>
        <span className="text-[10px] uppercase tracking-[.14em] text-steel">{r.legs.length} legs</span>
      </div>
      <div className="divide-y divide-line">
        {r.legs.map((leg) => (
          <div key={leg.leg} className="flex items-center gap-3 px-4 py-3">
            <span className={cn("grid size-8 shrink-0 place-items-center rounded-lg text-[10px] font-semibold", leg.leg === 1 ? "bg-white/10 text-winter" : "bg-signal/10 text-signal")}>{leg.leg === 1 ? "01" : "02"}</span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm"><span className="font-mono font-semibold">{leg.train}</span> <span className="text-steel">{leg.from} <span className="text-white/25">→</span> {leg.to}</span></p>
              <p className="mt-0.5 text-xs text-steel">{leg.event === "arrival" ? "Arrives" : "Leaves"} {stationName(leg.at)} · scheduled {istStamp(leg.scheduled)}</p>
            </div>
            {/* Observed (live) and predicted delays are labelled apart; a prediction never reads as a reading. */}
            <span className="shrink-0 text-right text-xs tabular-nums">
              {leg.live.reported_at && leg.live.delay_min != null && (
                <span className={cn("block", leg.live.fresh ? "text-reliable" : "text-signal")} title={`Live reading, ${humanAge(leg.live.age_min)} old`}>
                  Live {leg.live.delay_min >= 0 ? "+" : "−"}{Math.abs(leg.live.delay_min)} min
                </span>
              )}
              <span className={cn("block", leg.delay_p50 != null && leg.delay_p50 > 0 ? "text-medium" : "text-reliable")} title="Model estimate (median), not an observed delay">
                {leg.delay_p50 != null ? `Likely +${Math.round(leg.delay_p50)} min` : "No estimate"}
              </span>
              {leg.delay_p50 != null && <span className="block text-[10px] text-steel">predicted</span>}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

function TransferCard({ r }: { r: RiskResponse }) {
  const t = useT();
  const mct = r.min_connection_min ?? 30;
  const leg1 = r.legs[0];
  const est = likelyMinutesLeft(r.scheduled_slack_min, leg1.delay_p50, r.legs[1]?.delay_p50);
  return (
    <section aria-label="Transfer window" className="rounded-2xl border border-line bg-graphite p-4 shadow-sm">
      <SectionLabel>{t("transfer.title", { station: stationName(leg1.at) })}</SectionLabel>
      <div className="mt-3 grid grid-cols-3 gap-3 text-center">
        <div>
          <p className="font-display text-2xl font-semibold tabular">{r.scheduled_slack_min}<span className="text-sm text-steel"> {t("unit.min")}</span></p>
          <p className="text-[11px] text-steel">{t("transfer.planned")}</p>
        </div>
        <div>
          <p className="font-display text-2xl font-semibold tabular">{mct}<span className="text-sm text-steel"> {t("unit.min")}</span></p>
          <p className="text-[11px] text-steel">{t("transfer.needed")}</p>
        </div>
        <div>
          <p className={cn("font-display text-2xl font-semibold tabular", est !== null && est < mct ? "text-disruption" : "")}>{est !== null ? est : "—"}<span className="text-sm text-steel">{est !== null ? ` ${t("unit.min")}` : ""}</span></p>
          <p className="text-[11px] text-steel">{est !== null ? t("transfer.left") : t("transfer.none")}</p>
        </div>
      </div>
    </section>
  );
}

function Warnings({ r }: { r: RiskResponse }) {
  const ws = r.warnings.filter((w) => w !== "cancellation_not_modelled");
  if (!ws.length) return null;
  return (
    <ul className="space-y-1.5 text-xs text-steel">
      {ws.map((w) => (
        <li key={w} className="flex gap-2 rounded-md border border-signal/25 bg-signal/[0.05] px-2.5 py-1.5 text-winter/90">
          <span className="text-signal">!</span>
          {WARNING_TEXT[w] ?? w.replaceAll("_", " ")}
        </li>
      ))}
    </ul>
  );
}

function FogCard({ r }: { r: RiskResponse }) {
  const f = r.fog_risk;
  return (
    <section aria-label="Fog" className="rounded-2xl border border-fog/30 bg-fog/[0.04] p-4 shadow-sm">
      <p className="flex items-center gap-2 text-sm">
        <CloudFog className="size-4 text-fog" aria-hidden />
        {f ? (
          <>
            <span>
              Fog <span className="font-semibold">{BAND_LABEL[f.band].replace(" risk", "").toLowerCase()}</span>
              {f.driver ? <span className="text-steel"> · {f.driver}</span> : null}
            </span>
          </>
        ) : (
          <span className="text-steel">No fog estimate right now</span>
        )}
      </p>
      <More className="mt-2">
        {f ? (
          <p>An estimate from forecast humidity and wind, not a visibility forecast. Forecast {humanAge(f.age_min)} old{f.freshness === "aging" ? ", getting old" : ""}.</p>
        ) : (
          <p>The forecast is missing or the fog estimate failed its check, so predictions ignore weather.</p>
        )}
      </More>
    </section>
  );
}

function AlternativesPreview({ r }: { r: RiskResponse }) {
  return (
    <section aria-label="Alternatives" className="rounded-2xl border border-line bg-graphite p-4 shadow-sm">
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
      {risk?.fog_risk && code === risk.legs[0].at && <p className="mt-2 text-xs text-fog">Fog here: {risk.fog_risk.band}</p>}
    </div>
  );
}

/** Chronological timeline (E09): scheduled, reported and predicted events, with day changes. */
function Timeline({ risk }: { risk: RiskResponse }) {
  type Ev = { t: string; kind: "scheduled" | "reported" | "predicted"; text: string };
  const ev: Ev[] = [];
  for (const l of risk.legs) {
    ev.push({ t: l.scheduled, kind: "scheduled", text: `${l.train} ${l.event === "arrival" ? "due" : "leaves"}` });
    if (l.delay_p50 !== null) ev.push({ t: new Date(toMs(l.scheduled) + l.delay_p50 * 60_000).toISOString(), kind: "predicted", text: `${l.train} ${l.event === "arrival" ? "arrives" : "leaves"} (likely)` });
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
