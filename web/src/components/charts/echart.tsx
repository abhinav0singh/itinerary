"use client";
/** Tree-shaken ECharts v6 wrapper: resizes, disposes, respects reduced motion (frontend-studio recipe 5). */
import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { LineChart, BarChart, ScatterChart, CustomChart, GaugeChart } from "echarts/charts";
import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, MarkPointComponent, DatasetComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsCoreOption } from "echarts/core";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

echarts.use([GaugeChart, LineChart, BarChart, ScatterChart, CustomChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, MarkPointComponent, DatasetComponent, CanvasRenderer]);

export const CHART = {
  text: "#545B63",
  winter: "#1A1C22",
  line: "#D9D0BC",
  signal: "#213A51",
  reliable: "#3F6F57",
  disruption: "#A9402B",
  fog: "#5B6F82",
  medium: "#8E6420",
  font: "var(--font-inter), Inter, sans-serif",
};

/** Canvas can't read CSS variables, so resolve the next/font family names at runtime. */
export function cssFont(varName: string, fallback = "sans-serif"): string {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.body).getPropertyValue(varName).trim();
  return v ? `${v}, ${fallback}` : fallback;
}

export const baseAxis = {
  axisLine: { lineStyle: { color: CHART.line } },
  axisTick: { show: false },
  axisLabel: { color: CHART.text, fontSize: 11 },
  splitLine: { lineStyle: { color: CHART.line, opacity: 0.6 } },
};

export function EChart({ option, className = "h-72 w-full", ariaLabel, notMerge = false }: { option: EChartsCoreOption; className?: string; ariaLabel: string; notMerge?: boolean }) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  const reduced = useReducedMotion();

  useEffect(() => {
    if (!el.current) return;
    const c = echarts.init(el.current, undefined, { renderer: "canvas" });
    chart.current = c;
    const ro = new ResizeObserver(() => c.resize());
    ro.observe(el.current);
    return () => {
      ro.disconnect();
      c.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption(
      { backgroundColor: "transparent", textStyle: { fontFamily: cssFont("--font-inter"), color: CHART.text }, animation: !reduced, animationDuration: 300, ...option },
      { notMerge },
    );
  }, [option, reduced, notMerge]);

  return <div ref={el} className={className} role="img" aria-label={ariaLabel} />;
}
