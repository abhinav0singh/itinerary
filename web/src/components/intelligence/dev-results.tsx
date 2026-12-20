"use client";
/**
 * Development-data results, shown while the frozen final test has no score. Every number comes
 * from /eval/dev-results.json, written by tools/export_dev_results.py from reports/ (never typed).
 */
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";

type Row = {
  horizon: string; pair_days: number; fare_brier: number; best_baseline: string; baseline_brier: number;
  diff: number; diff_lo: number; diff_hi: number; ece: number; g4: string; g5: string; shows: string;
};
type DevResults = { kind: "development"; window: string; model_version: string; horizons: Row[]; sources: string[] };

const HORIZON: Record<string, string> = { H3: "3 days ahead", H1: "1 day ahead", H0: "Same day" };
const sign = (x: number) => (x > 0 ? "+" : "") + x.toFixed(3);

export function isDevResults(d: unknown): d is DevResults {
  const o = d as DevResults;
  return !!o && o.kind === "development" && Array.isArray(o.horizons) && o.horizons.every((r) => typeof r.fare_brier === "number");
}

export function DevResultsPanel() {
  const [data, setData] = useState<DevResults | null | undefined>(undefined);
  useEffect(() => {
    fetch("/eval/dev-results.json").then((r) => (r.ok ? r.json() : null)).then((d) => setData(isDevResults(d) ? d : null)).catch(() => setData(null));
  }, []);
  if (!data) return null;
  return (
    <section aria-label="Development results" className="rounded-3xl border border-white/10 bg-[#10171d] p-6 md:p-8">
      <div className="flex flex-wrap items-center gap-3">
        <p className="font-mono text-[10px] tracking-[.16em] text-[#77d7d0]">MEASURED ON DEVELOPMENT DATA</p>
        <Badge tone="medium">Not the final test</Badge>
      </div>
      <p className="mt-3 max-w-2xl text-sm leading-6 text-[#9aa6ad]">
        {data.model_version} against the best simple baseline, on journeys with exact recorded times ({data.window}).
        Brier score, lower is better; the difference has a 95% date-bootstrap interval. These numbers decide what the app may show,
        they are not an independent test.
      </p>
      <div className="mt-5 overflow-x-auto">
        <table className="w-full min-w-[620px] text-left text-sm text-white/85">
          <thead className="font-mono text-[10px] tracking-[.12em] text-white/40">
            <tr><th className="py-2">WHEN</th><th>PAIR-DAYS</th><th>FARE</th><th>BEST BASELINE</th><th>DIFFERENCE [95% CI]</th><th>APP SHOWS</th></tr>
          </thead>
          <tbody className="divide-y divide-white/10 tabular">
            {data.horizons.map((r) => (
              <tr key={r.horizon}>
                <td className="py-2.5">{HORIZON[r.horizon] ?? r.horizon}</td>
                <td>{r.pair_days.toLocaleString("en-IN")}</td>
                <td>{r.fare_brier.toFixed(3)}</td>
                <td>{r.baseline_brier.toFixed(3)} ({r.best_baseline})</td>
                <td className={r.diff_hi < 0 ? "text-[#c8f36d]" : ""}>{sign(r.diff)} [{sign(r.diff_lo)}, {sign(r.diff_hi)}]</td>
                <td>{r.shows === "band" ? "Risk band" : r.shows === "probability" ? "Probability" : "Facts only"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-xs text-white/40">Source: {data.sources.join(", ")}</p>
    </section>
  );
}
