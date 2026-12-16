"use client";
/** Tree-shaken ECharts v6 wrapper: resizes, disposes, respects reduced motion (frontend-studio recipe 5). */
import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { LineChart, BarChart, ScatterChart, CustomChart } from "echarts/charts";
import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, MarkPointComponent, DatasetComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsCoreOption } from "echarts/core";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

echarts.use([LineChart, BarChart, ScatterChart, CustomChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, MarkPointComponent, DatasetComponent, CanvasRenderer]);

export const CHART = {
  text: "#9BA5AD",
  winter: "#EAECE8",
  line: "#27313a",
  signal: "#E8AC72",
  reliable: "#67BBA5",
  disruption: "#F47E72",
  fog: "#B3C1CC",
  medium: "#E2C35D",
  font: "var(--font-inter), Inter, sans-serif",
};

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
      { backgroundColor: "transparent", textStyle: { fontFamily: CHART.font, color: CHART.text }, animation: !reduced, animationDuration: 300, ...option },
      { notMerge },
    );
  }, [option, reduced, notMerge]);

  return <div ref={el} className={className} role="img" aria-label={ariaLabel} />;
}
