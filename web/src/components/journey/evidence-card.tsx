"use client";
import { ShieldCheck, ShieldQuestion, Ban, Info } from "lucide-react";
import type { RiskResponse } from "@/lib/contracts";
import { evidenceView, toneClass, LEVEL_LABEL } from "@/lib/evidence";
import { istStamp } from "@/lib/time";
import { cn } from "@/lib/utils";

const HORIZON: Record<string, string> = {
  H0: "Same day: live running data may be used",
  H1: "1–2 days ahead: forecast and history, no live data",
  H3: "3+ days ahead: historical patterns only",
};

/** The evidence ladder headline (R07, R15). Text always accompanies colour. */
export function EvidenceCard({ r }: { r: RiskResponse }) {
  const v = evidenceView(r);
  const t = toneClass[v.tone];
  return (
    <section aria-labelledby="ev-h" className={cn("rounded-xl border p-5", t.border, t.bg)}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-steel">{v.kind === "no_risk" ? "Reported status" : LEVEL_LABEL[r.evidence_level]}</p>
        <p className="text-[11px] text-steel">{r.horizon}</p>
      </div>
      <div className="mt-2 flex items-end gap-3">
        {v.kind === "probability" && <p className={cn("font-display text-5xl font-semibold leading-none tabular", t.text)}>{v.pct}%</p>}
        <h2 id="ev-h" className={cn("font-display font-semibold", v.kind === "probability" ? "pb-1 text-base text-winter" : cn("text-3xl", t.text))}>
          {v.kind === "probability" ? "chance of missing the connection" : v.headline}
        </h2>
      </div>
      {v.kind === "probability" && v.band && <p className={cn("mt-1 text-sm", t.text)}>{v.band === "low" ? "Low" : v.band === "medium" ? "Medium" : "High"} risk</p>}
      <p className="mt-3 flex gap-2 text-sm text-steel">
        {v.kind === "probability" ? <ShieldCheck className="mt-0.5 size-4 shrink-0 text-reliable" aria-hidden /> : v.kind === "no_risk" ? <Ban className="mt-0.5 size-4 shrink-0" aria-hidden /> : <ShieldQuestion className="mt-0.5 size-4 shrink-0" aria-hidden />}
        <span>{v.basis}</span>
      </p>
      {v.kind === "facts" && (
        <ul className="mt-2 space-y-1 text-sm text-steel">
          {v.reasons.map((x) => (
            <li key={x} className="flex gap-2">
              <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              {x}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-[11px] text-steel">
        {HORIZON[r.horizon]} · computed {istStamp(r.predicted_at)} · model {r.model_version}
        {r.warnings.includes("baseline_engine") && " · baseline engine (FARE did not beat the best baseline)"}
      </p>
    </section>
  );
}
