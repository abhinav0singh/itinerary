"use client";
/**
 * FARE Intelligence: measured results (D06). Every number comes from eval/report.json; with no
 * report the page shows "unavailable". The layout preview uses watermarked synthetic data only.
 */
import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, XCircle, Clock3, Eye, EyeOff, FileWarning } from "lucide-react";
import { api, EVAL_URL } from "@/lib/api";
import type { EvalReport } from "@/lib/contracts/eval";
import { PREVIEW_REPORT } from "@/lib/mock/eval-preview";
import { EChart, CHART, baseAxis } from "@/components/charts/echart";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel } from "@/components/ui/misc";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export function Results() {
  const [report, setReport] = useState<EvalReport | null | undefined>(undefined);
  const [err, setErr] = useState<unknown>(null);
  const [preview, setPreview] = useState(false);
  useEffect(() => {
    api.evalReport().then(setReport).catch((e) => { setErr(e); setReport(null); });
  }, []);

  const shown = report ?? (preview ? PREVIEW_REPORT : null);

  return (
    <section aria-labelledby="results-h" className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="results-h" className="font-display text-2xl font-semibold tracking-tight">Measured results</h2>
          <p className="mt-1 max-w-2xl text-sm text-steel">
            Scored once by a frozen pipeline on held-out days (test window 16 Jan – 7 Feb 2026), on a journey population fixed before any test outcome was read. Exact-label pairs only in the headline; approximate pairs are reported separately.
          </p>
        </div>
        {!report && report !== undefined && (
          <Button variant={preview ? "secondary" : "outline"} size="sm" onClick={() => setPreview((p) => !p)} aria-pressed={preview}>
            {preview ? <EyeOff /> : <Eye />} {preview ? "Hide layout preview" : "Preview layout with synthetic data"}
          </Button>
        )}
      </div>

      {report === undefined && <Skeleton className="h-64" />}
      {err ? <Callout tone="error" title="The evaluation report could not be read">{err instanceof Error ? err.message : "Unknown error"}</Callout> : null}

      {report === null && !preview && (
        <div className="rounded-xl border border-dashed border-line p-6">
          <div className="flex items-start gap-3">
            <FileWarning className="mt-0.5 size-5 text-signal" aria-hidden />
            <div>
              <p className="font-medium">Results not available yet</p>
              <p className="mt-1 max-w-2xl text-sm text-steel">
                No evaluation report has been published. Gates G3–G5 are decided on development data, the repository is tagged <span className="font-mono">eval-freeze</span>, and the test window is scored once at 11:00 IST on 19 Dec. Until then this page shows no numbers, because every metric must come from the evaluation scripts, never typed by hand.
              </p>
              <p className="mt-2 text-xs text-steel">Expected at <span className="font-mono">{EVAL_URL}</span></p>
            </div>
          </div>
        </div>
      )}

      {shown && <ReportView r={shown} />}
    </section>
  );
}

const fmt = (n: number | null | undefined, d = 3) => (n === null || n === undefined ? "—" : n.toFixed(d));
const pct = (n: number) => `${Math.round(n * 100)}%`;

function ReportView({ r }: { r: EvalReport }) {
  const synthetic = !!r.synthetic;
  return (
    <div className={cn("flex flex-col gap-5", synthetic && "synthetic-watermark")}>
      {synthetic && (
        <Callout tone="warning" title="Synthetic layout preview">
          Every number below is invented to show the layout. None of it is a result. Real values replace it automatically when <span className="font-mono">eval/report.json</span> is published.
        </Callout>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Serving engine" value={r.engine === "fare" ? "FARE" : "Best baseline"} sub={r.engine === "baseline" ? "FARE did not beat the best baseline (G4)" : `model ${r.model_version}`} />
        <Kpi label="Highest evidence shown" value={r.evidence_cap === "probability" ? "Probability" : r.evidence_cap === "band" ? "Bands only" : "Facts only"} sub={r.calibration_method ? `calibration: ${r.calibration_method}` : "no calibration"} />
        <Kpi label="Test pair-days" value={r.samples.test_pair_days.toLocaleString("en-IN")} sub={`${r.samples.exact_pair_days} exact · ${r.samples.approximate_pair_days} approximate · ${r.samples.pairs} pairs`} />
        <Kpi label="Missed connections" value={r.samples.test_missed_events === null ? "—" : String(r.samples.test_missed_events)} sub={`${r.samples.calibration_missed_events} in the calibration window`} />
      </div>

      <section aria-label="Decision gates" className="rounded-xl border border-line bg-graphite p-4">
        <SectionLabel>Decision gates</SectionLabel>
        <ul className="mt-3 grid gap-2 md:grid-cols-2">
          {r.gates.map((g) => (
            <li key={g.id} className="flex gap-3 rounded-lg border border-line bg-obsidian/40 p-3">
              {g.status === "pass" ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-reliable" aria-hidden /> : g.status === "fail" ? <XCircle className="mt-0.5 size-4 shrink-0 text-disruption" aria-hidden /> : <Clock3 className="mt-0.5 size-4 shrink-0 text-steel" aria-hidden />}
              <div className="text-sm">
                <p><span className="font-mono text-xs text-steel">{g.id}</span> {g.name} · <span className={g.status === "pass" ? "text-reliable" : g.status === "fail" ? "text-disruption" : "text-steel"}>{g.status}</span></p>
                <p className="text-xs text-steel">{g.detail}</p>
                {g.fallback_applied && <p className="text-xs text-signal">Fallback applied: {g.fallback_applied}</p>}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <div className="grid gap-4 xl:grid-cols-2">
        <BrierChart r={r} />
        <ReliabilityChart r={r} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <section aria-label="Delay accuracy" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Delay accuracy (MAE, minutes)</SectionLabel>
          <table className="mt-3 w-full text-sm">
            <thead><tr className="text-left text-xs text-steel"><th className="font-normal">Model</th><th className="text-right font-normal">All</th><th className="text-right font-normal">Fog nights</th></tr></thead>
            <tbody>{r.delay_mae.map((m) => <tr key={m.model} className="border-t border-line"><td className="py-1.5">{m.model}</td><td className="text-right tabular">{fmt(m.overall, 1)}</td><td className="text-right tabular">{fmt(m.fog_nights, 1)}</td></tr>)}</tbody>
          </table>
          {r.range_coverage && <p className="mt-3 text-xs text-steel">P10–P90 range coverage {pct(r.range_coverage.observed)} (target {pct(r.range_coverage.target.low)}–{pct(r.range_coverage.target.high)}).</p>}
        </section>
        <section aria-label="Fog ablation" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Does weather help? (ablation)</SectionLabel>
          {r.fog_ablation ? (
            <table className="mt-3 w-full text-sm">
              <thead><tr className="text-left text-xs text-steel"><th className="font-normal">Variant</th><th className="text-right font-normal">Fog-night MAE</th><th className="text-right font-normal">Brier</th></tr></thead>
              <tbody>{r.fog_ablation.map((a) => <tr key={a.variant} className="border-t border-line"><td className="py-1.5">{a.variant === "with_weather" ? "With fog features" : "No weather"}</td><td className="text-right tabular">{fmt(a.fog_night_mae, 1)}</td><td className="text-right tabular">{fmt(a.brier)}</td></tr>)}</tbody>
            </table>
          ) : <p className="mt-3 text-sm text-steel">Not reported.</p>}
          {r.fog_proxy && <p className="mt-3 text-xs text-steel">Fog proxy vs climatology: Brier skill {fmt(r.fog_proxy.brier_skill)}, hit rate {pct(r.fog_proxy.hit_rate)}, false-alarm ratio {pct(r.fog_proxy.false_alarm_ratio)} (gate: skill &gt; 0, hit ≥ 60%, FAR ≤ 50%).</p>}
        </section>
        <section aria-label="Approximate labels" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Approximate-label pairs (separate)</SectionLabel>
          {r.approximate ? (
            <p className="mt-3 text-sm">Agreement Brier <span className="tabular">{fmt(r.approximate.agreement_brier)}</span> on {r.approximate.n} pair-days.</p>
          ) : <p className="mt-3 text-sm text-steel">Not reported.</p>}
          <p className="mt-2 text-xs text-steel">Agreement with estimated outcomes, not validation: leg 2 passes through the change station, so its departure time is estimated. Never pooled into the headline.</p>
        </section>
      </div>

      <section aria-label="Alert metrics" className="overflow-x-auto rounded-xl border border-line bg-graphite p-4">
        <SectionLabel>Alerts across feed scenarios (median, range over seeds)</SectionLabel>
        <table className="mt-3 w-full min-w-[720px] text-sm">
          <thead>
            <tr className="text-left text-xs text-steel">
              <th className="font-normal">Scenario</th><th className="text-right font-normal">Lead time</th><th className="text-right font-normal">Missed without alert</th><th className="text-right font-normal">False alerts</th><th className="text-right font-normal">Alerts / journey</th><th className="text-right font-normal">Flip-flops</th><th className="text-right font-normal">API calls / journey</th>
            </tr>
          </thead>
          <tbody>
            {r.alert_metrics.map((m) => (
              <tr key={m.scenario} className="border-t border-line">
                <td className="py-2 capitalize">{m.scenario} <span className="text-xs text-steel">({m.seeds} seeds)</span></td>
                <Cell v={m.lead_time_h} f={(x) => `${x.toFixed(1)} h`} />
                <Cell v={m.missed_disruption_rate} f={pct} />
                <Cell v={m.false_alert_rate} f={pct} />
                <Cell v={m.alerts_per_journey} f={(x) => x.toFixed(2)} />
                <Cell v={m.flip_flop_share} f={pct} />
                <Cell v={m.api_calls_per_journey} f={(x) => x.toFixed(1)} />
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-steel">Targets set before scoring: median lead time ≥ 2 h, missed without a 60-min warning ≤ 30%, false alerts ≤ 40%, ≤ 1.5 alerts per journey, flip-flops in under 5% of journeys.</p>
      </section>

      <section aria-label="Limitations" className="rounded-xl border border-line bg-graphite p-4">
        <SectionLabel>Limitations</SectionLabel>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-steel">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        <p className="mt-3 text-[11px] text-steel">
          Report {r.schema_version} · generated {r.generated_at} · seed {r.seed} · data hash <span className="font-mono">{r.data_hash}</span>
          {r.freeze && <> · frozen at tag <span className="font-mono">{r.freeze.tag}</span></>}
          {r.freeze?.post_test_changes.length ? " · includes post-test fixes (not independent)" : ""}
        </p>
      </section>
    </div>
  );
}

function Kpi({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="rounded-xl border border-line bg-graphite p-4">
      <p className="text-xs text-steel">{label}</p>
      <p className="mt-1 font-display text-2xl font-semibold tabular">{value}</p>
      <p className="mt-0.5 text-xs text-steel">{sub}</p>
    </div>
  );
}

function Cell({ v, f }: { v: { median: number; min: number; max: number } | null; f: (x: number) => string }) {
  if (!v) return <td className="text-right text-steel">—</td>;
  return <td className="text-right tabular">{f(v.median)} <span className="text-xs text-steel">({f(v.min)}–{f(v.max)})</span></td>;
}

function BrierChart({ r }: { r: EvalReport }) {
  const option = useMemo(() => {
    const rows = r.connection_brier;
    return {
      grid: { left: 150, right: 30, top: 10, bottom: 30 },
      tooltip: { trigger: "item", backgroundColor: "#161C22", borderColor: CHART.line, textStyle: { color: CHART.winter } },
      xAxis: { type: "value", min: 0, max: Math.ceil(Math.max(...rows.map((x) => x.ci?.high ?? x.brier)) * 125) / 100, ...baseAxis, name: "Brier (lower is better)", nameLocation: "middle", nameGap: 22, nameTextStyle: { color: CHART.text, fontSize: 11 } },
      yAxis: { type: "category", data: rows.map((x) => x.label), inverse: true, ...baseAxis, splitLine: { show: false } },
      series: [
        { type: "bar", data: rows.map((x) => ({ value: x.brier, itemStyle: { color: x.model === "fare" ? CHART.signal : "#3a4651", borderRadius: 3 } })), barWidth: 16, label: { show: true, position: "right", color: CHART.winter, formatter: (p: { value: number }) => p.value.toFixed(3) } },
        {
          type: "custom",
          name: "95% interval",
          data: rows.map((x, i) => [i, x.ci?.low ?? x.brier, x.ci?.high ?? x.brier]),
          renderItem: (_: unknown, api: { value: (i: number) => number; coord: (v: number[]) => number[] }) => {
            const y = api.value(0), lo = api.coord([api.value(1), y]), hi = api.coord([api.value(2), y]);
            return { type: "group", children: [
              { type: "line", shape: { x1: lo[0], y1: lo[1], x2: hi[0], y2: hi[1] }, style: { stroke: CHART.winter, lineWidth: 1.2 } },
              { type: "line", shape: { x1: lo[0], y1: lo[1] - 5, x2: lo[0], y2: lo[1] + 5 }, style: { stroke: CHART.winter } },
              { type: "line", shape: { x1: hi[0], y1: hi[1] - 5, x2: hi[0], y2: hi[1] + 5 }, style: { stroke: CHART.winter } },
            ] };
          },
          z: 10,
        },
      ],
    };
  }, [r]);
  return (
    <section aria-label="Connection Brier score vs baselines" className="rounded-xl border border-line bg-graphite p-4">
      <SectionLabel>Connection risk vs baselines (exact pairs)</SectionLabel>
      <EChart option={option} className="mt-2 h-56 w-full" ariaLabel="Bar chart of Brier scores with 95% date-bootstrap intervals for FARE and baselines" />
      {r.brier_difference && (
        <p className="text-xs text-steel">
          Difference vs {r.brier_difference.vs}: {r.brier_difference.mean.toFixed(3)} (95% interval {r.brier_difference.ci.low.toFixed(3)} to {r.brier_difference.ci.high.toFixed(3)}){" "}
          <Badge tone={r.brier_difference.ci.high < 0 ? "reliable" : "disruption"}>{r.brier_difference.ci.high < 0 ? "interval below zero" : "not significant"}</Badge>
        </p>
      )}
    </section>
  );
}

function ReliabilityChart({ r }: { r: EvalReport }) {
  const option = useMemo(() => ({
    grid: { left: 48, right: 20, top: 16, bottom: 40 },
    tooltip: { trigger: "item", backgroundColor: "#161C22", borderColor: CHART.line, textStyle: { color: CHART.winter } },
    xAxis: { type: "value", min: 0, max: 1, ...baseAxis, name: "predicted probability", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: CHART.text, fontSize: 11 } },
    yAxis: { type: "value", min: 0, max: 1, ...baseAxis, name: "observed rate", nameTextStyle: { color: CHART.text, fontSize: 11 } },
    series: [
      { type: "line", data: [[0, 0], [1, 1]], showSymbol: false, lineStyle: { color: CHART.text, type: "dashed", opacity: 0.6 }, silent: true },
      {
        type: "custom",
        data: r.reliability.filter((b) => b.ci).map((b) => [b.mean_p, b.ci!.low, b.ci!.high]),
        renderItem: (_: unknown, api: { value: (i: number) => number; coord: (v: number[]) => number[] }) => {
          const a = api.coord([api.value(0), api.value(1)]), b = api.coord([api.value(0), api.value(2)]);
          return { type: "line", shape: { x1: a[0], y1: a[1], x2: b[0], y2: b[1] }, style: { stroke: CHART.fog, lineWidth: 1, opacity: 0.7 } };
        },
      },
      { type: "scatter", data: r.reliability.map((b) => ({ value: [b.mean_p, b.observed, b.n] })), symbolSize: (v: number[]) => 6 + Math.sqrt(v[2]), itemStyle: { color: CHART.signal }, tooltip: { formatter: (p: { value: number[] }) => `predicted ${p.value[0].toFixed(2)} · observed ${p.value[1].toFixed(2)} · n=${p.value[2]}` } },
    ],
  }), [r]);
  return (
    <section aria-label="Reliability plot" className="rounded-xl border border-line bg-graphite p-4">
      <SectionLabel>Calibration (reliability plot)</SectionLabel>
      <EChart option={option} className="mt-2 h-56 w-full" ariaLabel="Reliability plot: predicted probability against observed miss rate, with intervals" />
      <p className="text-xs text-steel">ECE (10 bins): {r.ece === null ? "—" : r.ece.toFixed(3)} · a percentage is shown to passengers only when ECE ≤ 0.05 and skill over B0 is significant. Point size = pair-days in the bin.</p>
    </section>
  );
}
