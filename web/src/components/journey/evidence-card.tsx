"use client";
import { ShieldCheck, ShieldQuestion, Ban, Info } from "lucide-react";
import { useT } from "@/lib/i18n";
import type { RiskResponse } from "@/lib/contracts";
import { evidenceView, toneClass, LEVEL_LABEL } from "@/lib/evidence";
import { istStamp } from "@/lib/time";
import { cn } from "@/lib/utils";
import { More } from "@/components/ui/misc";
import { useMemo } from "react";
import { EChart, CHART, cssFont } from "@/components/charts/echart";

const TONE_HEX: Record<string, string> = { reliable: CHART.reliable, medium: CHART.medium, disruption: CHART.disruption, fog: CHART.fog, neutral: CHART.signal };

/** Half-ring gauge for the miss chance (ECharts). Only drawn when a probability may be shown. */
function MissGauge({ pct, color }: { pct: number; color: string }) {
  const option = useMemo(
    () => ({
      series: [
        {
          type: "gauge",
          startAngle: 200,
          endAngle: -20,
          min: 0,
          max: 100,
          radius: "100%",
          center: ["50%", "62%"],
          progress: { show: true, width: 14, roundCap: true, itemStyle: { color } },
          axisLine: { roundCap: true, lineStyle: { width: 14, color: [[1, "rgba(33,58,81,0.08)"]] } },
          pointer: { show: false },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: { show: false },
          anchor: { show: false },
          title: { show: false },
          detail: { valueAnimation: true, offsetCenter: [0, "-2%"], fontSize: 40, fontWeight: 600, fontFamily: cssFont("--font-space-grotesk"), color, formatter: "{value}%" },
          data: [{ value: pct }],
        },
      ],
    }),
    [pct, color],
  );
  return <EChart option={option} className="h-32 w-44 shrink-0" ariaLabel={`${pct}% chance of missing the connection`} />;
}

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
    <section aria-labelledby="ev-h" className={cn("rounded-xl border p-5", t.border, t.bg)}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-steel">{v.kind === "no_risk" ? "Reported status" : LEVEL_LABEL[r.evidence_level]}</p>
      </div>
      <div className={cn("mt-2 flex gap-3", v.kind === "probability" ? "items-center" : "items-end")}>
        {v.kind === "probability" && <MissGauge pct={v.pct} color={TONE_HEX[v.tone] ?? CHART.signal} />}
        <h2 id="ev-h" className={cn("font-display font-semibold", v.kind === "probability" ? "text-lg text-winter" : cn("text-3xl", t.text))}>
          {v.kind === "probability" ? tr("ev.missChance") : v.headline}
        </h2>
      </div>
      {v.kind === "probability" && v.band && <p className={cn("mt-1 text-sm", t.text)}>{tr(v.band === "low" ? "ev.low" : v.band === "medium" ? "ev.medium" : "ev.high")}</p>}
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
    </section>
  );
}
