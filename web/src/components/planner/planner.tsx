"use client";
/**
 * Journey Planner (R01–R04). Inputs persist across navigation; validation explains every problem
 * in plain language before anything is sent.
 */
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, ArrowDown, CircleCheck, CircleAlert, TriangleAlert, Sparkles, RotateCcw, MoonStar } from "lucide-react";
import { useCorridor } from "@/hooks/use-corridor";
import { useJourney, type Draft } from "@/lib/store";
import { validateJourney, MAX_DAYS_AHEAD, type ValidationResult } from "@/lib/journey";
import { istDateKey, istTime, istDay, WEEKDAYS } from "@/lib/time";
import type { Train } from "@/lib/corridor";
import type { JourneyRequest } from "@/lib/contracts";
import { Combobox, type Option } from "./combobox";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel } from "@/components/ui/misc";
import { SyntheticTag } from "@/components/shell/data-source-badge";
import { errorCopy } from "@/lib/api/errors";
import { cn } from "@/lib/utils";

const addDays = (d: string, n: number) => new Date(Date.parse(d) + n * 86_400_000).toISOString().slice(0, 10);

export function toRequest(d: Draft): JourneyRequest | null {
  if (!d.from || !d.change || !d.to || !d.date || !d.leg1_train || !d.leg2_train) return null;
  return { from: d.from, change: d.change, to: d.to, date: d.date, leg1_train: d.leg1_train, leg2_train: d.leg2_train, ...(d.leg2_date ? { leg2_date: d.leg2_date } : {}) };
}

function trainHint(t: Train, from?: string, to?: string) {
  const a = t.stops.find((s) => s.station === from);
  const b = t.stops.find((s) => s.station === to);
  if (a && b && b.seq > a.seq) {
    const nextDay = b.day_offset - a.day_offset;
    return `${from} ${a.sched_dep ?? a.sched_arr} → ${to} ${b.sched_arr ?? b.sched_dep}${nextDay > 0 ? ` (+${nextDay} day)` : ""} · runs ${t.operating_days.length === 7 ? "daily" : t.operating_days.map((d) => WEEKDAYS[d]).join(" ")}`;
  }
  return `${t.stops[0].station} → ${t.stops[t.stops.length - 1].station}`;
}

export function Planner() {
  const router = useRouter();
  const { corridor, error, retry } = useCorridor();
  const { draft, setDraft, resetDraft, submit, setOriginal } = useJourney();
  const [today] = useState(() => istDateKey(Date.now()));

  const stationOpts = (filter?: (code: string) => boolean): Option[] =>
    (corridor?.stations ?? [])
      .filter((s) => !filter || filter(s.code))
      .map((s) => ({ value: s.code, label: s.name, hint: s.change_station ? `${s.city} · change station` : s.city, keywords: `${s.city} ${s.name_hi ?? ""}` }));

  const trainOpts = (from: string, to: string): Option[] => {
    const all = corridor?.trains ?? [];
    return all
      .map((t) => {
        const a = t.stops.find((s) => s.station === from);
        const b = t.stops.find((s) => s.station === to);
        const serves = !from || !to || (a && b && b.seq > a.seq);
        return { t, serves };
      })
      .sort((x, y) => Number(y.serves) - Number(x.serves))
      .map(({ t, serves }) => ({
        value: t.number,
        label: t.name,
        hint: serves ? trainHint(t, from, to) : `Does not run ${from} → ${to}`,
        badge: !t.verified ? "unverified" : undefined,
        disabled: !serves,
      }));
  };

  const req = toRequest(draft);
  const validation: ValidationResult | null = useMemo(() => {
    if (!corridor || !req) return null;
    return validateJourney(req, { train: (n) => corridor.trains.find((t) => t.number === n), station: (c) => corridor.stations.find((s) => s.code === c) }, today);
  }, [corridor, req, today]);

  const issuesFor = (f: string) => validation?.issues.filter((i) => i.field === f) ?? [];
  const errorFor = (f: string) => issuesFor(f).some((i) => i.severity === "error");

  // Pick an example the current timetable can actually check (fixtures or the live corridor).
  const example = () => {
    const fallback: Partial<Draft> = { from: "NDLS", change: "CNB", to: "BSB", date: addDays(today, 1), leg1_train: "12560", leg2_train: "04403", leg2_date: undefined };
    if (!corridor) return setDraft(fallback);
    const ctx = { train: (n: string) => corridor.trains.find((t) => t.number === n), station: (c: string) => corridor.stations.find((s) => s.code === c) };
    const changes = corridor.stations.filter((s) => s.change_station).map((s) => s.code);
    const prefer = (a: string) => (a === "CNB" ? 0 : 1);
    for (const change of [...changes].sort((a, b) => prefer(a) - prefer(b))) {
      for (const t1 of corridor.trains) {
        const i = t1.stops.findIndex((x) => x.station === change);
        if (i <= 0) continue;
        for (const t2 of corridor.trains) {
          if (t2.number === t1.number) continue;
          const j = t2.stops.findIndex((x) => x.station === change);
          if (j < 0 || j === t2.stops.length - 1) continue;
          const from = t1.stops[0].station;
          const to = t2.stops[t2.stops.length - 1].station;
          if (from === to) continue;
          for (let d = 1; d <= 3; d++) {
            const cand: Partial<Draft> = { from, change, to, date: addDays(today, d), leg1_train: t1.number, leg2_train: t2.number, leg2_date: undefined };
            const r = toRequest({ ...draft, ...cand } as Draft);
            if (r && validateJourney(r, ctx, today).ok) return setDraft(cand);
          }
        }
      }
    }
    setDraft(fallback);
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!req || !validation?.ok) return;
    submit(req);
    setOriginal(req);
    router.push("/journey");
  };

  if (error)
    return (
      <div className="p-6">
        <Callout tone="error" title={errorCopy(error).title} action={<Button size="sm" variant="secondary" onClick={retry}>Retry</Button>}>
          {errorCopy(error).body}
        </Callout>
      </div>
    );

  return (
    <div className="mx-auto grid max-w-[1320px] gap-6 p-4 lg:grid-cols-[1fr_380px] lg:p-8">
      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate aria-describedby="planner-help">
        <section className="relative isolate overflow-hidden rounded-[1.75rem] border border-white/10 bg-[#0d1419] p-5 md:p-7" aria-labelledby="planner-title">
          <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_88%_28%,rgba(119,215,208,.1),transparent_34%),linear-gradient(120deg,transparent_50%,rgba(200,243,109,.035))]" />
          <div className="flex flex-wrap items-end justify-between gap-5">
            <div>
              <p className="mb-3 flex items-center gap-2 font-mono text-[10px] tracking-[.2em] text-[#c8f36d]"><span className="size-1.5 rounded-full bg-[#c8f36d]" /> JOURNEY BUILDER / 01</p>
              <h2 id="planner-title" className="font-display text-3xl font-medium tracking-[-.035em] text-white md:text-4xl">Plan the connection.</h2>
              <p id="planner-help" className="mt-2 max-w-xl text-sm leading-6 text-[#9aa6ad]">
                Set both trains and your change station. We’ll check the transfer window before you travel.
              </p>
            </div>
          <div className="flex gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={resetDraft}>
              <RotateCcw /> Clear
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={example}>
              <Sparkles /> Fill an example
            </Button>
          </div>
          </div>
          <div className="mt-7 hidden max-w-[620px] grid-cols-[auto_1fr_auto_1fr_auto] items-center gap-3 md:grid" aria-hidden="true">
            <RoutePoint label="ORIGIN" active />
            <span className="h-px bg-gradient-to-r from-[#c8f36d]/80 to-[#77d7d0]/50" />
            <RoutePoint label="CHANGE" active />
            <span className="h-px bg-gradient-to-r from-[#77d7d0]/50 to-white/15" />
            <RoutePoint label="ARRIVAL" />
          </div>
        </section>

        {!corridor ? (
          <Skeleton className="h-96" />
        ) : (
          <>
            <fieldset className="rounded-xl border border-line bg-graphite p-4 lg:p-5">
              <legend className="px-1 text-xs font-semibold uppercase tracking-[0.14em] text-steel">Route</legend>
              <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr_auto_1fr] md:items-end">
                <Combobox label="From" value={draft.from} onChange={(v) => setDraft({ from: v })} options={stationOpts()} placeholder="Station or code" emptyText="Only Delhi–Patna stations for now." invalid={errorFor("corridor")} />
                <ArrowRight className="mx-auto mb-3 hidden size-4 text-steel md:block" aria-hidden />
                <Combobox label="Change at" value={draft.change} onChange={(v) => setDraft({ change: v })} options={stationOpts((c) => !!corridor.stations.find((s) => s.code === c)?.change_station)} placeholder="Change station" emptyText="Changes are supported at Kanpur, Lucknow, Prayagraj and Varanasi." invalid={errorFor("transfer")} />
                <ArrowRight className="mx-auto mb-3 hidden size-4 text-steel md:block" aria-hidden />
                <Combobox label="To" value={draft.to} onChange={(v) => setDraft({ to: v })} options={stationOpts()} placeholder="Station or code" emptyText="No corridor station matches." />
              </div>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <div>
                  <label htmlFor="date" className="mb-1.5 block text-xs font-medium text-steel">
                    Date you board leg 1
                  </label>
                  <input
                    id="date"
                    type="date"
                    min={today}
                    max={addDays(today, MAX_DAYS_AHEAD)}
                    value={draft.date}
                    onChange={(e) => setDraft({ date: e.target.value })}
                    aria-invalid={errorFor("dates") || undefined}
                    className={cn("h-11 w-full rounded-lg border bg-obsidian/60 px-3 text-sm text-winter [color-scheme:light] focus:border-signal focus:outline-none", errorFor("dates") ? "border-disruption/70" : "border-line")}
                  />
                </div>
              </div>
            </fieldset>

            <div className="grid gap-4 md:grid-cols-2">
              <fieldset className="rounded-xl border border-line bg-graphite p-4">
                <legend className="px-1 text-xs font-semibold uppercase tracking-[0.14em] text-steel">Leg 1 · {draft.from || "from"} → {draft.change || "change"}</legend>
                <Combobox label="Train" value={draft.leg1_train} onChange={(v) => setDraft({ leg1_train: v })} options={trainOpts(draft.from, draft.change)} placeholder="Number or name, e.g. 12560" emptyText="No corridor train matches that number or name." invalid={errorFor("leg1")} />
                <IssueList issues={issuesFor("leg1")} />
              </fieldset>
              <fieldset className="rounded-xl border border-line bg-graphite p-4">
                <legend className="px-1 text-xs font-semibold uppercase tracking-[0.14em] text-steel">Leg 2 · {draft.change || "change"} → {draft.to || "to"}</legend>
                <Combobox label="Train" value={draft.leg2_train} onChange={(v) => setDraft({ leg2_train: v })} options={trainOpts(draft.change, draft.to)} placeholder="Number or name, e.g. 04403" emptyText="No corridor train matches. Leading zeros count: try 04403." invalid={errorFor("leg2")} />
                <IssueList issues={issuesFor("leg2")} />
              </fieldset>
            </div>

            <IssueList issues={[...issuesFor("corridor"), ...issuesFor("transfer"), ...issuesFor("dates")]} />

            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-steel">We don’t check seats or book tickets.</p>
              <Button type="submit" size="lg" disabled={!validation?.ok}>
                Check connection risk <ArrowRight />
              </Button>
            </div>
          </>
        )}
      </form>

      <aside aria-label="Validation summary" className="lg:sticky lg:top-20 lg:self-start">
        <Summary v={validation} draft={draft} complete={!!req} />
      </aside>
    </div>
  );
}

function RoutePoint({ label, active = false }: { label: string; active?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className={cn("flex size-3 items-center justify-center rounded-full border", active ? "border-[#c8f36d] bg-[#c8f36d]/15" : "border-white/30")}>
        {active && <span className="size-1 rounded-full bg-[#c8f36d]" />}
      </span>
      <span className="font-mono text-[9px] tracking-[.15em] text-white/45">{label}</span>
    </div>
  );
}

function IssueList({ issues }: { issues: { message: string; severity: "error" | "warning"; code: string }[] }) {
  if (!issues.length) return null;
  return (
    <ul className="mt-2 space-y-1.5" aria-live="polite">
      {issues.map((i) => (
        <li key={i.code + i.message} className={cn("flex gap-2 text-sm", i.severity === "error" ? "text-disruption" : "text-signal")}>
          {i.severity === "error" ? <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden /> : <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />}
          <span className="text-winter/90">{i.message}</span>
        </li>
      ))}
    </ul>
  );
}

function Summary({ v, draft, complete }: { v: ValidationResult | null; draft: Draft; complete: boolean }) {
  if (!complete || !v)
    return (
      <div className="rounded-xl border border-dashed border-line p-5 text-sm text-steel">
        <SectionLabel>Your journey</SectionLabel>
        <p className="mt-2">Fill in the form. We check it as you go.</p>
      </div>
    );
  return (
    <div className="rounded-xl border border-line bg-graphite p-5">
      <div className="flex items-center justify-between">
        <SectionLabel>Your journey</SectionLabel>
        <SyntheticTag />
      </div>
      {v.ok ? (
        <p className="mt-2 flex items-center gap-2 text-sm text-reliable">
          <CircleCheck className="size-4" aria-hidden /> Valid connection
        </p>
      ) : (
        <p className="mt-2 flex items-center gap-2 text-sm text-disruption">
          <CircleAlert className="size-4" aria-hidden /> Needs changes before it can be checked
        </p>
      )}
      {v.leg1 && (
        <ol className="mt-4 space-y-0 text-sm">
          <Stop code={draft.from} time={v.leg1.depart} label={`Board ${v.leg1.train.number}`} />
          <Rail text={`${v.leg1.train.number} ${v.leg1.train.name}`} />
          <Stop code={draft.change} time={v.leg1.arrive} label="Arrive" accent />
          {v.leg2 && (
            <>
              <li className="ml-[5px] border-l-2 border-dashed border-signal/60 py-2 pl-5 text-xs text-signal">
                {v.slackMin} min to change{v.slackMin! >= 30 ? ` (${v.slackMin! - 30} min beyond the 30-min minimum)` : ""}
              </li>
              <Stop code={draft.change} time={v.leg2.depart} label={`Board ${v.leg2.train.number}`} accent />
              <Rail text={`${v.leg2.train.number} ${v.leg2.train.name}`} />
              <Stop code={draft.to} time={v.leg2.arrive} label="Arrive" />
            </>
          )}
        </ol>
      )}
      {v.ok && (
        <dl className="mt-4 grid grid-cols-2 gap-y-1.5 border-t border-line pt-3 text-xs">
          <dt className="text-steel">Evidence expected</dt>
          <dd className="text-right">{!v.inPopulation ? "Facts only" : v.labelQuality === "exact" ? "Probability, if gates pass" : "Band at most"}</dd>
          <dt className="text-steel">Label quality</dt>
          <dd className="text-right">{v.labelQuality === "exact" ? "Exact (leg 2 starts here)" : "Approximate (leg 2 passes through)"}</dd>
          {v.leg2 && v.leg2.depart.slice(0, 10) !== v.leg1!.arrive.slice(0, 10) && (
            <>
              <dt className="text-steel">Midnight</dt>
              <dd className="flex items-center justify-end gap-1 text-right">
                <MoonStar className="size-3" aria-hidden /> crosses into the next day
              </dd>
            </>
          )}
        </dl>
      )}
    </div>
  );
}

function Stop({ code, time, label, accent }: { code: string; time: string; label: string; accent?: boolean }) {
  return (
    <li className="flex items-center gap-3">
      <span className={cn("size-3 rounded-full border-2", accent ? "border-signal" : "border-winter")} aria-hidden />
      <span className="flex-1">
        <span className="font-medium">{code}</span> <span className="text-xs text-steel">{label}</span>
      </span>
      <span className="text-right tabular">
        {istTime(time)} <span className="text-xs text-steel">{istDay(time)}</span>
      </span>
    </li>
  );
}
function Rail({ text }: { text: string }) {
  return (
    <li className="ml-[5px] flex items-center gap-2 border-l-2 border-line py-2 pl-5 text-xs text-steel">
      <ArrowDown className="size-3" aria-hidden /> {text}
    </li>
  );
}
