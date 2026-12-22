"use client";
/**
 * FARE Intelligence: final results come from eval/report.json. Until it is published,
 * show the development results, including the reported Stage 2 alert replay.
 * The layout preview uses watermarked synthetic data only.
 */
import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, XCircle, Clock3, Eye, EyeOff, FileWarning } from "lucide-react";
import { api, EVAL_URL } from "@/lib/api";
import type { EvalReport } from "@/lib/contracts/eval";
import { PREVIEW_REPORT } from "@/lib/mock/eval-preview";
import { EChart, CHART, baseAxis } from "@/components/charts/echart";
import { Button } from "@/components/ui/button";
import { Callout, Skeleton, SectionLabel, More } from "@/components/ui/misc";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { DevResultsPanel } from "./dev-results";

export function Results() {
  const [report, setReport] = useState<EvalReport | null | undefined>(undefined);
  const [err, setErr] = useState<unknown>(null);
  const [preview, setPreview] = useState(false);
  useEffect(() => {
    api.evalReport().then(setReport).catch((e) => { setErr(e); setReport(null); });
  }, []);

  const shown = report ?? (preview ? PREVIEW_REPORT : null);

  return (
    <section aria-labelledby="results-h" className="flex flex-col gap-7">
      <div className="relative isolate overflow-hidden rounded-[2rem] border border-white/10 bg-[#0d1419] px-6 py-7 md:px-10 md:py-10">
        <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_82%_40%,rgba(200,243,109,.12),transparent_34%),linear-gradient(115deg,transparent_45%,rgba(119,215,208,.05))]" />
        <div className="grid gap-8 lg:grid-cols-[1.1fr_.9fr] lg:items-end">
          <div>
            <div className="mb-6 flex items-center gap-3 font-mono text-[10px] tracking-[.2em] text-[#c8f36d]">
              <span className="size-2 rounded-full bg-[#c8f36d] shadow-[0_0_14px_rgba(200,243,109,.7)]" /> FARE / MODEL EVALUATION
            </div>
            <h2 id="results-h" className="max-w-3xl font-display text-4xl font-medium leading-[1.04] tracking-[-.045em] text-white md:text-6xl">Does the signal<br className="hidden sm:block" /> hold up?</h2>
            <p className="mt-5 max-w-xl text-sm leading-6 text-[#a2adb3] md:text-base">We compare connection-risk predictions with simple baselines on held-out winter journeys. Every score stays traceable to its evaluation report.</p>
          </div>
          <div className="grid grid-cols-2 gap-3 lg:max-w-xl lg:justify-self-end">
            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="font-mono text-[9px] tracking-[.15em] text-white/40">REPORT STATUS</p>
              <p className="mt-2 text-lg font-medium text-[#ffc66d]">{report === undefined ? "Checking…" : report ? "Published" : "Pending"}</p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="font-mono text-[9px] tracking-[.15em] text-white/40">EVALUATION WINDOW</p>
              <p className="mt-2 text-lg font-medium text-white">Winter 2026</p>
            </div>
            <div className="col-span-2 flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-black/20 p-4">
              <span className="text-sm text-white/55">Connection quality · delay error · alert value</span>
              {!report && report !== undefined && (
                <Button variant={preview ? "secondary" : "outline"} size="sm" onClick={() => setPreview((p) => !p)} aria-pressed={preview} className="shrink-0 border-white/15 text-white hover:bg-white/10">
                  {preview ? <EyeOff /> : <Eye />} {preview ? "Hide preview" : "Preview layout"}
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-white/10 pb-4">
        <div>
          <p className="font-mono text-[10px] tracking-[.18em] text-[#77d7d0]">BENCHMARK REPORT</p>
          <h3 className="mt-2 font-display text-2xl font-semibold tracking-tight text-white">Results &amp; methodology</h3>
        </div>
        {!report && report !== undefined && (
          <span className="font-mono text-[10px] tracking-[.12em] text-white/35">FINAL SCORES NOT RELEASED</span>
        )}
      </div>

      {report === undefined && <Skeleton className="h-64" />}
      {err ? <Callout tone="error" title="The evaluation report could not be read">{err instanceof Error ? err.message : "Unknown error"}</Callout> : null}

      {report === null && !preview && <DevResultsPanel />}

      {report === null && !preview && (
        <Callout title="Stage 2 alert replay · Development only">
          The development replay gave <strong>29.8% missed disruptions</strong> for the baseline-v1 model with the proposed first-fresh-High rule (fare-v1 with the same rule missed more)
          (A4 polling, normal-feed simulation), versus <strong>54.4%</strong> in the{" "}
          <a className="underline" href="https://github.com/abhinav0singh/itinerary/blob/main/reports/alert_eval_dev_baseline.json">historical baseline-v1 replay</a>.
          The run covered 15 service days; reported uncertainty was 25%–36%, and slower or patchier feeds stayed above 30%.
          This is not a final test or a production alert rate. The proposed rule is not live.
        </Callout>
      )}

      {report === null && !preview && (
        <div className="grid gap-0 overflow-hidden rounded-3xl border border-white/10 bg-[#10171d] lg:grid-cols-[.85fr_1.15fr]">
          <div className="border-b border-white/10 p-6 md:p-8 lg:border-b-0 lg:border-r">
            <div className="flex items-center gap-2 font-mono text-[10px] tracking-[.16em] text-white/45"><FileWarning className="size-4 text-[#ffc66d]" aria-hidden /> REPORT NOT PUBLISHED</div>
            <p className="mt-6 font-display text-3xl font-medium tracking-tight text-white">No score yet.</p>
            <p className="mt-3 max-w-md text-sm leading-6 text-[#9aa6ad]">The final held-out test is scored only after the model is frozen. Until then this page shows development-data results only; there are no placeholder numbers.</p>
            <div className="mt-6 flex items-center gap-3 text-xs text-white/40"><span className="h-px w-9 bg-[#ffc66d]" /> Scored only after the evaluation freeze · held-out winter data</div>
          </div>
          <div className="p-6 md:p-8">
            <p className="font-mono text-[10px] tracking-[.16em] text-[#77d7d0]">WHAT GETS SCORED</p>
            <div className="mt-4 divide-y divide-white/10">
              {[["01", "Connection risk", "Brier score · lower is better"], ["02", "Arrival delay", "Mean absolute error · minutes"], ["03", "Early warnings", "Lead time, misses & false alerts"]].map(([n, title, detail]) => (
                <div key={n} className="grid grid-cols-[2rem_1fr] gap-3 py-3 first:pt-0 last:pb-0">
                  <span className="font-mono text-[10px] text-white/30">{n}</span>
                  <div><p className="text-sm font-medium text-white">{title}</p><p className="mt-1 text-xs text-[#89959c]">{detail}</p></div>
                </div>
              ))}
            </div>
            <More className="mt-5 border-t border-white/10 pt-4 text-sm text-white/65">
              <p>The test is scored once, by script, after the model is frozen. Expected at <span className="font-mono text-[#77d7d0]">{EVAL_URL}</span>.</p>
            </More>
          </div>
        </div>
      )}

      {shown && <ReportView r={shown} />}
    </section>
  );
}

const PLAIN: Record<string, string> = { fare: "Fog Mode", b0: "Past miss rate", b1: "Time gap only", b2: "Latest delay only" };
const plainName = (r: EvalReport, labelOrModel: string) => {
  const row = r.connection_brier.find((x) => x.model === labelOrModel || x.label === labelOrModel);
  return (row && PLAIN[row.model]) ?? row?.label ?? labelOrModel;
};

const fmt = (n: number | null | undefined, d = 3) => (n === null || n === undefined ? "—" : n.toFixed(d));
const pct = (n: number) => `${Math.round(n * 100)}%`;

function ReportView({ r }: { r: EvalReport }) {
  const synthetic = !!r.synthetic;
  return (
    <div className={cn("flex flex-col gap-5", synthetic && "synthetic-watermark")}>
      {synthetic && (
        <Callout tone="warning" title="Synthetic layout preview">
          Made-up numbers to show the layout. Not results.
        </Callout>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Engine" value={r.engine === "fare" ? "FARE" : "Best baseline"} sub={r.engine === "baseline" ? "FARE did not beat it" : r.model_version} />
        <Kpi label="Passengers see" value={r.evidence_cap === "probability" ? "Percentages" : r.evidence_cap === "band" ? "Low / medium / high" : "Facts only"} sub="" />
        <Kpi label="Test journeys" value={r.samples.test_pair_days.toLocaleString("en-IN")} sub={`${r.samples.pairs} train pairs`} />
        <Kpi label="Missed connections" value={r.samples.test_missed_events === null ? "—" : String(r.samples.test_missed_events)} sub="in the test" />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <BrierChart r={r} />
        <ReliabilityChart r={r} />
      </div>

      <details className="group rounded-xl border border-line">
        <summary className="flex cursor-pointer list-none items-center justify-between p-4 text-sm font-medium [&::-webkit-details-marker]:hidden">
          All the numbers
          <span className="text-steel transition-transform group-open:rotate-90" aria-hidden>›</span>
        </summary>
        <div className="flex flex-col gap-4 border-t border-line p-4">
      <section aria-label="Decision gates" className="rounded-xl border border-line bg-graphite p-4">
        <SectionLabel>Checks</SectionLabel>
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

      <div className="grid gap-4 lg:grid-cols-3">
        <section aria-label="Delay accuracy" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Delay error (minutes)</SectionLabel>
          <table className="mt-3 w-full text-sm">
            <thead><tr className="text-left text-xs text-steel"><th className="font-normal">Model</th><th className="text-right font-normal">All</th><th className="text-right font-normal">Fog nights</th></tr></thead>
            <tbody>{r.delay_mae.map((m) => <tr key={m.model} className="border-t border-line"><td className="py-1.5">{m.model}</td><td className="text-right tabular">{fmt(m.overall, 1)}</td><td className="text-right tabular">{fmt(m.fog_nights, 1)}</td></tr>)}</tbody>
          </table>
          {r.range_coverage && <p className="mt-3 text-xs text-steel">P10–P90 range coverage {pct(r.range_coverage.observed)} (target {pct(r.range_coverage.target.low)}–{pct(r.range_coverage.target.high)}).</p>}
        </section>
        <section aria-label="Fog ablation" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Does weather help?</SectionLabel>
          {r.fog_ablation ? (
            <table className="mt-3 w-full text-sm">
              <thead><tr className="text-left text-xs text-steel"><th className="font-normal">Variant</th><th className="text-right font-normal">Fog-night MAE</th><th className="text-right font-normal">Brier</th></tr></thead>
              <tbody>{r.fog_ablation.map((a) => <tr key={a.variant} className="border-t border-line"><td className="py-1.5">{a.variant === "with_weather" ? "With fog features" : "No weather"}</td><td className="text-right tabular">{fmt(a.fog_night_mae, 1)}</td><td className="text-right tabular">{fmt(a.brier)}</td></tr>)}</tbody>
            </table>
          ) : <p className="mt-3 text-sm text-steel">Not reported.</p>}
          {r.fog_proxy && <p className="mt-3 text-xs text-steel">Fog proxy vs climatology: Brier skill {fmt(r.fog_proxy.brier_skill)}, hit rate {pct(r.fog_proxy.hit_rate)}, false-alarm ratio {pct(r.fog_proxy.false_alarm_ratio)} (gate: skill &gt; 0, hit ≥ 60%, FAR ≤ 50%).</p>}
        </section>
        <section aria-label="Approximate labels" className="rounded-xl border border-line bg-graphite p-4">
          <SectionLabel>Pairs with estimated times</SectionLabel>
          {r.approximate ? (
            <p className="mt-3 text-sm">Agreement Brier <span className="tabular">{fmt(r.approximate.agreement_brier)}</span> on {r.approximate.n} pair-days.</p>
          ) : <p className="mt-3 text-sm text-steel">Not reported.</p>}
          <p className="mt-2 text-xs text-steel">Agreement with estimated outcomes, not validation: leg 2 passes through the change station, so its departure time is estimated. Never pooled into the headline.</p>
        </section>
      </div>

      <section aria-label="Alert metrics" className="overflow-x-auto rounded-xl border border-line bg-graphite p-4">
        <SectionLabel>Alerts in replays</SectionLabel>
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
      </details>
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
      tooltip: { trigger: "item", backgroundColor: "#11181e", borderColor: CHART.line, textStyle: { color: CHART.winter } },
      xAxis: { type: "value", min: 0, max: Math.ceil(Math.max(...rows.map((x) => x.ci?.high ?? x.brier)) * 125) / 100, ...baseAxis, name: "error (lower is better)", nameLocation: "middle", nameGap: 22, nameTextStyle: { color: CHART.text, fontSize: 11 } },
      yAxis: { type: "category", data: rows.map((x) => PLAIN[x.model] ?? x.label), inverse: true, ...baseAxis, splitLine: { show: false } },
      series: [
        { type: "bar", data: rows.map((x) => ({ value: x.brier, itemStyle: { color: x.model === "fare" ? CHART.signal : "#60717a", borderRadius: 3 } })), barWidth: 16, label: { show: true, position: "right", color: CHART.winter, formatter: (p: { value: number }) => p.value.toFixed(3) } },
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
      <SectionLabel>Accuracy vs simple guesses</SectionLabel>
      <EChart option={option} className="mt-2 h-56 w-full" ariaLabel="Bar chart of Brier scores with 95% date-bootstrap intervals for FARE and baselines" />
      {r.brier_difference && (
        <p className="text-xs text-steel">
          {r.brier_difference.ci.high < 0 ? <Badge tone="reliable">Clearly better than “{plainName(r, r.brier_difference.vs)}”</Badge> : <Badge tone="disruption">Not clearly better than “{plainName(r, r.brier_difference.vs)}”</Badge>}
        </p>
      )}
    </section>
  );
}

function ReliabilityChart({ r }: { r: EvalReport }) {
  const option = useMemo(() => ({
    grid: { left: 48, right: 20, top: 16, bottom: 40 },
    tooltip: { trigger: "item", backgroundColor: "#11181e", borderColor: CHART.line, textStyle: { color: CHART.winter } },
    xAxis: { type: "value", min: 0, max: 1, ...baseAxis, name: "predicted", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: CHART.text, fontSize: 11 } },
    yAxis: { type: "value", min: 0, max: 1, ...baseAxis, name: "actually missed", nameTextStyle: { color: CHART.text, fontSize: 11 } },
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
      <SectionLabel>Do the percentages hold up?</SectionLabel>
      <EChart option={option} className="mt-2 h-56 w-full" ariaLabel="Reliability plot: predicted probability against observed miss rate, with intervals" />
      <p className="text-xs text-steel">Closer to the diagonal is better. Error {r.ece === null ? "—" : r.ece.toFixed(3)}.</p>
    </section>
  );
}
