"use client";
import { ShieldCheck, ShieldQuestion, Ban, Info } from "lucide-react";
import { useT } from "@/lib/i18n";
import type { RiskResponse } from "@/lib/contracts";
import { evidenceView, toneClass, LEVEL_LABEL } from "@/lib/evidence";
import { istStamp } from "@/lib/time";
import { cn } from "@/lib/utils";
import { More } from "@/components/ui/misc";
import Paper from "@mui/material/Paper";

const HORIZON: Record<string, string> = {
  H0: "Same day: live running data may be used",
  H1: "1–2 days ahead: forecast and history, no live data",
  H3: "3+ days ahead: historical patterns only",
};

/** The evidence ladder headline (R07, R15). Text always accompanies colour. */
export function EvidenceCard({ r }: { r: RiskResponse }) {
  const tr = useT();
  const v = evidenceView(r);
  const t = toneClass[v.tone];
  return (
    <Paper component="section" variant="outlined" aria-labelledby="ev-h" className={cn("rounded-2xl border p-5 shadow-sm", t.border, t.bg)}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-steel">{v.kind === "no_risk" ? "Reported status" : v.kind === "probability" ? "Connection outlook" : LEVEL_LABEL[r.evidence_level]}</p>
        {v.kind === "probability" && v.band && <span className={cn("rounded-full border px-2.5 py-1 text-[10px] font-medium", t.border, t.text)}>{tr(v.band === "low" ? "ev.low" : v.band === "medium" ? "ev.medium" : "ev.high")}</span>}
      </div>
      {v.kind === "probability" ? (
        <div className="mt-4 rounded-xl border border-white/[.06] bg-[linear-gradient(135deg,rgba(255,255,255,.035),transparent_55%),repeating-linear-gradient(90deg,transparent_0_31px,rgba(255,255,255,.018)_32px)] p-4">
          <div className="flex items-end gap-3">
            <h2 id="ev-h" className={cn("font-display text-5xl font-semibold leading-none tracking-[-.06em] tabular-nums", t.text)}>{v.pct}<span className="ml-1 text-2xl">%</span></h2>
            <p className="mb-1 max-w-[155px] text-sm leading-snug text-winter">{tr("ev.missChance")}</p>
          </div>
          <div className="relative mt-5 h-1.5 overflow-visible rounded-full bg-white/10"><span className={cn("block h-full rounded-full", v.tone === "disruption" ? "bg-disruption" : v.tone === "medium" ? "bg-medium" : "bg-reliable")} style={{ width: `${Math.max(2, v.pct)}%` }} /><i className="absolute -top-1 size-3 rounded-full border-2 border-obsidian bg-winter shadow-[0_0_12px_rgba(255,255,255,.45)]" style={{ left: `calc(${Math.min(100, Math.max(0, v.pct))}% - 6px)` }} /></div>
          <div className="mt-2 flex justify-between text-[9px] uppercase tracking-[.13em] text-steel"><span>Connection holds</span><span>Miss risk</span></div>
        </div>
      ) : <h2 id="ev-h" className={cn("mt-3 font-display text-3xl font-semibold", t.text)}>{v.headline}</h2>}
      {v.kind === "facts" && (
        <ul className="mt-3 space-y-1 text-sm text-steel">
          {v.reasons.map((x) => (
            <li key={x} className="flex gap-2">
              <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              {x}
            </li>
          ))}
        </ul>
      )}
      <More className="mt-3">
        <p className="flex gap-2">
          {v.kind === "probability" ? <ShieldCheck className="size-3.5 shrink-0 text-reliable" aria-hidden /> : v.kind === "no_risk" ? <Ban className="size-3.5 shrink-0" aria-hidden /> : <ShieldQuestion className="size-3.5 shrink-0" aria-hidden />}
          {v.basis}
        </p>
        <p>{HORIZON[r.horizon]}. Computed {istStamp(r.predicted_at)}, model {r.model_version}.</p>
        {r.warnings.includes("baseline_engine") && <p>Using the baseline engine: FARE did not beat it.</p>}
        <p>Cancellations are not predicted, only shown when reported.</p>
      </More>
    </Paper>
  );
}
