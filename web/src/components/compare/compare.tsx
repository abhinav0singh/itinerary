"use client";
/** Compare Alternatives (R10, E07, E08): original kept, ranked by supported risk then arrival. */
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, GitCompareArrows, Undo2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Alternative, RiskResponse } from "@/lib/contracts";
import { useJourney } from "@/lib/store";
import { BAND_LABEL, BAND_TONE, toneClass, evidenceView } from "@/lib/evidence";
import { errorCopy } from "@/lib/api/errors";
import { istDateKey, istDay, istTime, minutesBetween, toMs } from "@/lib/time";
import { stationName } from "@/lib/mock/reference";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel } from "@/components/ui/misc";
import { SyntheticTag } from "@/components/shell/data-source-badge";
import { cn } from "@/lib/utils";

export function Compare() {
  const router = useRouter();
  const { submitted, original, submit, setOriginal } = useJourney();
  const base = original ?? submitted;
  const [risk, setRisk] = useState<RiskResponse | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!base) return;
    let alive = true;
    setErr(null);
    setRisk(null);
    api.risk(base).then((r) => alive && setRisk(r.data)).catch((e) => alive && setErr(e));
    return () => { alive = false; };
  }, [base, nonce]);

  if (!base)
    return (
      <div className="mx-auto max-w-xl p-6 text-center">
        <GitCompareArrows className="mx-auto size-10 text-steel" aria-hidden />
        <h2 className="mt-3 font-display text-xl font-semibold">Nothing to compare yet</h2>
        <p className="mt-1 text-sm text-steel">Check a journey first.</p>
        <Button asChild className="mt-4"><Link href="/plan">Plan a journey</Link></Button>
      </div>
    );

  const choose = (a: Alternative) => {
    if (!original) setOriginal(base);
    submit({ ...base, leg2_train: a.leg2_train, leg2_date: istDateKey(toMs(a.depart)) });
    router.push("/journey");
  };
  const restore = () => { submit(base); router.push("/journey"); };
  const isAltActive = submitted && submitted.leg2_train !== base.leg2_train;

  return (
    <div className="mx-auto flex max-w-[1180px] flex-col gap-6 p-4 lg:p-8">
      <section className="relative isolate overflow-hidden rounded-[1.75rem] border border-white/10 bg-[#0d1419] p-5 md:p-7" aria-labelledby="compare-title">
        <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_87%_45%,rgba(200,243,109,.1),transparent_32%),linear-gradient(120deg,transparent_52%,rgba(119,215,208,.04))]" />
        <div className="flex flex-wrap items-end justify-between gap-5">
          <div>
            <p className="mb-3 flex items-center gap-2 font-mono text-[10px] tracking-[.2em] text-[#77d7d0]"><GitCompareArrows className="size-3.5" /> CONNECTION OPTIONS / 02</p>
            <h2 id="compare-title" className="font-display text-3xl font-medium tracking-[-.035em] text-white md:text-4xl">Find a better margin.</h2>
            <p className="mt-2 max-w-xl text-sm leading-6 text-[#9aa6ad]">
              Later trains from {stationName(base.change)} to {stationName(base.to)}. Compare the time you gain before changing.
            </p>
          </div>
        {isAltActive && (
          <Button variant="secondary" size="sm" onClick={restore}><Undo2 /> Back to my original journey</Button>
        )}
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-x-3 gap-y-2 font-mono text-[9px] tracking-[.14em] text-white/40">
          <span className="rounded-full border border-white/10 bg-black/15 px-3 py-1.5">YOUR CURRENT TRAIN</span>
          <ArrowRight className="size-3 text-white/25" />
          <span className="rounded-full border border-[#c8f36d]/25 bg-[#c8f36d]/[.06] px-3 py-1.5 text-[#c8f36d]">LATER DEPARTURES</span>
          <span className="ml-auto text-white/30">SEATS NOT CHECKED</span>
        </div>
      </section>

      {err ? (
        <Callout tone="error" title={errorCopy(err).title} action={<Button size="sm" variant="secondary" onClick={() => setNonce((n) => n + 1)}>Retry</Button>}>{errorCopy(err).body}</Callout>
      ) : !risk ? (
        <div className="space-y-3" aria-busy><Skeleton className="h-24" /><Skeleton className="h-48" /></div>
      ) : (
        <>
          <section aria-label="Original journey" className="rounded-xl border border-signal/40 bg-signal/[0.05] p-4">
            <div className="flex items-center gap-2"><SectionLabel>Your original journey</SectionLabel><SyntheticTag /></div>
            <Row
              train={risk.legs[1].train}
              name={risk.legs[1].train_name ?? ""}
              depart={risk.legs[1].scheduled}
              arrive={null}
              slack={risk.scheduled_slack_min}
              risk={originalRisk(risk)}
              action={<Button size="sm" variant="ghost" onClick={restore}>View</Button>}
            />
          </section>

          <section aria-label="Alternatives" className="rounded-xl border border-line bg-graphite">
            {risk.alternatives.length === 0 ? (
              <div className="p-6 text-center">
                <p className="font-medium">No alternatives found</p>
                <p className="mt-1 text-sm text-steel">No other train from {base.change} to {base.to} within 12 hours.</p>
              </div>
            ) : (
              <ol className="divide-y divide-line">
                {risk.alternatives.map((a, i) => (
                  <li key={a.leg2_train + a.depart} className="px-4">
                    <Row
                      rank={i + 1}
                      train={a.leg2_train}
                      name={a.train_name ?? ""}
                      depart={a.depart}
                      arrive={a.arrive}
                      slack={a.slack_min}
                      risk={a.miss_probability != null ? { text: `${Math.round(a.miss_probability * 100)}% miss`, tone: a.risk_band ? BAND_TONE[a.risk_band] : "neutral" } : a.risk_band ? { text: BAND_LABEL[a.risk_band], tone: BAND_TONE[a.risk_band] } : { text: "Risk unknown", tone: "neutral", note: "Not enough validated evidence for this train; ranked after trains with a supported risk." }}
                      action={<Button size="sm" onClick={() => choose(a)}>Reassess <ArrowRight /></Button>}
                      current={submitted?.leg2_train === a.leg2_train}
                    />
                  </li>
                ))}
              </ol>
            )}
          </section>
          <p className="text-xs text-steel">Your original journey stays saved.</p>
        </>
      )}
    </div>
  );
}

function originalRisk(r: RiskResponse) {
  const v = evidenceView(r);
  if (v.kind === "probability") return { text: `${v.pct}% miss`, tone: v.tone };
  if (v.kind === "band") return { text: v.headline, tone: v.tone };
  if (v.kind === "no_risk") return { text: v.headline, tone: v.tone };
  return { text: "Facts only", tone: v.tone };
}

function Row({ rank, train, name, depart, arrive, slack, risk, action, current }: { rank?: number; train: string; name: string; depart: string; arrive: string | null; slack: number; risk: { text: string; tone: keyof typeof toneClass; note?: string }; action: React.ReactNode; current?: boolean }) {
  return (
    <div className={cn("grid grid-cols-[auto_1fr_auto] items-center gap-4 py-3 md:grid-cols-[32px_1.4fr_1fr_1fr_1fr_auto]", current && "opacity-80")}>
      <span className="hidden text-sm text-steel tabular md:block">{rank ?? "—"}</span>
      <div className="min-w-0">
        <p className="truncate"><span className="font-mono text-signal">{train}</span> {name}</p>
        {current && <p className="text-xs text-reliable">Currently selected</p>}
      </div>
      <p className="hidden text-sm tabular md:block">dep {istTime(depart)} <span className="text-xs text-steel">{istDay(depart)}</span></p>
      <p className="hidden text-sm tabular md:block">{arrive ? <>arr {istTime(arrive)} <span className="text-xs text-steel">{istDay(arrive)}</span></> : "—"}</p>
      <div className="hidden md:block">
        <p className={cn("text-sm font-medium", toneClass[risk.tone].text)}>{risk.text}</p>
        <p className="text-xs text-steel">{slack} min to change{arrive ? ` · ${Math.round(minutesBetween(depart, arrive) / 6) / 10} h ride` : ""}</p>
        {risk.note && <p className="text-[11px] text-steel">{risk.note}</p>}
      </div>
      <div className="md:hidden col-span-1 text-right">
        <p className={cn("text-sm font-medium", toneClass[risk.tone].text)}>{risk.text}</p>
        <p className="text-xs text-steel">dep {istTime(depart)} · {slack} min</p>
      </div>
      <div className="col-span-3 md:col-span-1 md:justify-self-end">{action}</div>
    </div>
  );
}
