"use client";
import { useMemo } from "react";
import type { ReplayResponse } from "@/lib/contracts/replay";
import type { ReplaySnapshot } from "@/lib/replay/snapshot";
import { bounds } from "@/lib/replay/snapshot";
import { EChart, CHART, baseAxis } from "@/components/charts/echart";
import { istTime, toMs } from "@/lib/time";
import { BAND_TONE } from "@/lib/evidence";

const toneHex = { reliable: CHART.reliable, medium: CHART.medium, disruption: CHART.disruption, neutral: CHART.text, fog: CHART.fog } as const;

/**
 * Risk over replay time (D05). Drawn only from frames up to τ; the x-axis spans the whole window
 * so the future stays visibly empty. Bands are never plotted as numbers: band-only frames appear
 * in the colour strip, not on the probability axis.
 */
export function RiskTimeline({ replay, snap, connectionMs }: { replay: ReplayResponse; snap: ReplaySnapshot; connectionMs: number | null }) {
  const b = bounds(replay);
  const option = useMemo(() => {
    const prob = snap.history.filter((f) => f.fare?.evidence_level === "probability").map((f) => [toMs(f.t), f.fare!.miss_probability]);
    const delay = snap.history.map((f) => [toMs(f.t), f.feed.find((x) => x.leg === 1)?.delay_min ?? null]);
    const alerts = snap.history
      .filter((f) => f.alert.action === "alert" || f.alert.action === "all_clear" || (f.alert.transition && f.alert.action === "transition"))
      .map((f) => ({
        value: [toMs(f.t), f.fare?.miss_probability ?? 0.95],
        name: f.alert.action === "alert" ? "Alert sent" : f.alert.action === "all_clear" ? "All clear" : f.alert.transition,
        itemStyle: { color: f.alert.action === "alert" ? CHART.disruption : f.alert.action === "all_clear" ? CHART.reliable : CHART.medium },
      }));
    const vlines: object[] = [{ xAxis: snap.tau, lineStyle: { color: CHART.signal, width: 1.5, type: "solid" }, label: { formatter: "now", color: CHART.signal, position: "insideEndTop" } }];
    if (connectionMs) vlines.push({ xAxis: connectionMs, lineStyle: { color: CHART.winter, type: "dashed", opacity: 0.5 }, label: { formatter: "connection", color: CHART.text, position: "insideEndBottom" } });

    return {
      grid: { left: 44, right: 48, top: 24, bottom: 32 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#161C22",
        borderColor: CHART.line,
        textStyle: { color: CHART.winter, fontSize: 12 },
        valueFormatter: (v: number | null) => (v === null || v === undefined ? "—" : String(v)),
        axisPointer: { lineStyle: { color: CHART.line } },
      },
      xAxis: {
        type: "time",
        min: b.start,
        max: b.end,
        ...baseAxis,
        splitLine: { show: false },
        axisLabel: { ...baseAxis.axisLabel, formatter: (v: number) => istTime(new Date(v).toISOString()) },
      },
      yAxis: [
        { type: "value", min: 0, max: 1, name: "miss p", nameTextStyle: { color: CHART.text, fontSize: 10 }, ...baseAxis, axisLabel: { ...baseAxis.axisLabel, formatter: (v: number) => `${Math.round(v * 100)}%` } },
        { type: "value", name: "leg 1 delay", nameTextStyle: { color: CHART.text, fontSize: 10 }, ...baseAxis, splitLine: { show: false }, axisLabel: { ...baseAxis.axisLabel, formatter: "{value}m" } },
      ],
      series: [
        {
          name: "Miss probability",
          type: "line",
          data: prob,
          showSymbol: false,
          step: "end",
          lineStyle: { color: CHART.signal, width: 2 },
          areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: "rgba(232,172,114,0.28)" }, { offset: 1, color: "rgba(232,172,114,0)" }] } },
          markLine: {
            symbol: "none",
            silent: true,
            data: [
              { yAxis: 0.6, lineStyle: { color: CHART.disruption, type: "dotted", opacity: 0.6 }, label: { formatter: "alert 0.6", color: CHART.disruption, fontSize: 10, position: "insideStartTop" } },
              { yAxis: 0.3, lineStyle: { color: CHART.reliable, type: "dotted", opacity: 0.6 }, label: { formatter: "clear 0.3", color: CHART.reliable, fontSize: 10, position: "insideStartTop" } },
              ...vlines,
            ],
          },
        },
        { name: "Leg 1 reported delay (feed)", type: "line", yAxisIndex: 1, data: delay, step: "end", showSymbol: false, connectNulls: false, lineStyle: { color: CHART.fog, width: 1.25, type: "dashed" } },
        { name: "Alert events", type: "scatter", data: alerts, symbolSize: 11, z: 5, tooltip: { formatter: (p: { name: string }) => p.name } },
      ],
      legend: { show: false },
    };
  }, [snap, b.start, b.end, connectionMs]);

  // Evidence strip: one cell per frame up to τ, coloured by band (or grey for facts / none).
  const span = b.end - b.start;
  return (
    <section aria-label="Risk over time" className="rounded-xl border border-line bg-graphite p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-sm font-semibold">Risk over time</h3>
        <ul className="flex flex-wrap gap-3 text-[11px] text-steel">
          <li className="flex items-center gap-1.5"><span className="h-0.5 w-4 bg-signal" />miss probability</li>
          <li className="flex items-center gap-1.5"><span className="h-0 w-4 border-t border-dashed border-fog" />leg 1 reported delay</li>
          <li className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-disruption" />alert</li>
          <li className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-reliable" />all clear</li>
        </ul>
      </div>
      <EChart option={option} className="mt-2 h-64 w-full" ariaLabel="Chart of miss probability and reported delay up to the playhead" />
      <div className="relative mt-1 h-2.5 overflow-hidden rounded-sm bg-graphite-2" aria-hidden>
        {snap.history.map((f, i) => {
          const next = snap.history[i + 1];
          const t0 = toMs(f.t);
          const t1 = next ? toMs(next.t) : Math.min(snap.tau + b.step, b.end);
          const band = f.fare?.risk_band;
          return (
            <span
              key={f.t}
              className="absolute inset-y-0"
              style={{ left: `${((t0 - b.start) / span) * 100}%`, width: `${((t1 - t0) / span) * 100}%`, background: band ? toneHex[BAND_TONE[band]] : "transparent", opacity: 0.75 }}
            />
          );
        })}
      </div>
      <p className="mt-1 text-[11px] text-steel">Band strip: green low, yellow medium, red high. Empty to the right of the playhead because nothing later is known yet.</p>
    </section>
  );
}
