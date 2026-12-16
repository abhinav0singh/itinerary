"use client";
/**
 * Under the Hood: the AWS architecture (V4 "Architecture", V4.1 A4/A6), as an interactive diagram.
 * Pick a flow to trace it; click a service for what it does. Fallback for SeeCode, which is a
 * local-only skill (see web/README.md).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { animate, stagger } from "animejs";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

type Node = { id: string; label: string; sub: string; x: number; y: number; w?: number; kind: "aws" | "ext" | "client"; detail: string };
type Edge = { from: string; to: string; label?: string };

const N: Node[] = [
  { id: "user", label: "Passenger", sub: "browser", x: 40, y: 230, kind: "client", detail: "Opens the Next.js app. No API keys in browser code; the API URL comes from an Amplify environment variable." },
  { id: "amplify", label: "AWS Amplify Hosting", sub: "Next.js web app", x: 200, y: 230, kind: "aws", detail: "Builds and hosts web/ from the repository. Every deploy is tagged with its git commit." },
  { id: "apigw", label: "Amazon API Gateway", sub: "stage demo · 5 rps, burst 10", x: 390, y: 230, kind: "aws", detail: "Five endpoints: journey risk, subscriptions, replays, corridor, health. Throttled to protect the data budget; partner keys on a usage plan (P1)." },
  { id: "risk", label: "Risk Lambda", sub: "container image (ECR) · LightGBM", x: 590, y: 150, kind: "aws", detail: "Validates the journey, reads the pinned model version and the caches, applies the evidence ladder, returns risk with every input's age. Never calls an external service on a passenger request." },
  { id: "subs", label: "Subscriptions Lambda", sub: "subscribe · unsubscribe", x: 590, y: 320, kind: "aws", detail: "Creates one SNS topic per subscription (A6) and stores only a salted hash of the email. Unsubscribe deletes the topic." },
  { id: "s3", label: "Amazon S3", sub: "models · replays · eval", x: 800, y: 70, kind: "aws", detail: "Versioned model files with a manifest (commit, data hash, metrics), precomputed replays, and eval/report.json." },
  { id: "ddb", label: "Amazon DynamoDB", sub: "live · forecast · timetable · subs · quota", x: 800, y: 230, w: 190, kind: "aws", detail: "On-demand tables: live_status, forecast_cache, tracked_trains, subscriptions, timetable. Conditional writes give the quota guard and idempotent alerts." },
  { id: "bedrock", label: "Amazon Bedrock", sub: "plain-language (P1)", x: 800, y: 0, kind: "aws", detail: "Rewords only the response fields in English or Hindi; numbers are checked against the result, with a deterministic template as the fallback." },
  { id: "sns", label: "Amazon SNS", sub: "topic per subscription", x: 800, y: 390, kind: "aws", detail: "Email confirmation and alerts, at-least-once. Each email carries its alert id and an unsubscribe link." },
  { id: "eb15", label: "EventBridge", sub: "every 15 min", x: 390, y: 470, kind: "aws", detail: "Wakes the poller each tick." },
  { id: "poller", label: "Poller Lambda", sub: "adaptive polling + alerts", x: 590, y: 470, kind: "aws", detail: "Polls trains past their freshness deadline first, then by priority, within the quota; evaluates each subscription's alert state on new evidence only." },
  { id: "rail", label: "RailRadar", sub: "live running status", x: 1030, y: 470, kind: "ext", detail: "External. Display-only terms. Key in SSM Parameter Store, read by Lambda at start." },
  { id: "eb3", label: "EventBridge", sub: "every 3 h", x: 390, y: 600, kind: "aws", detail: "Wakes the forecast ingest." },
  { id: "fc", label: "Forecast ingest Lambda", sub: "6 corridor points, 48 h", x: 590, y: 600, kind: "aws", detail: "Fetches humidity, dew point, wind, cloud and weather code; stores a content hash so a refetch of identical values is not new evidence." },
  { id: "meteo", label: "Open-Meteo", sub: "forecasts", x: 1030, y: 600, kind: "ext", detail: "External. Non-commercial terms recorded in the repo." },
  { id: "email", label: "Passenger inbox", sub: "alert email", x: 1030, y: 390, kind: "client", detail: "Confirmation first; nothing is sent while pending." },
  { id: "cw", label: "CloudWatch + Budgets", sub: "alarms · $10 / $20", x: 1030, y: 230, kind: "aws", detail: "Alarms on poller and ingest failures and API 5xx; AWS Budgets alerts at $10 and $20." },
];

const E: Edge[] = [
  { from: "user", to: "amplify" }, { from: "amplify", to: "apigw" }, { from: "apigw", to: "risk" }, { from: "apigw", to: "subs" },
  { from: "risk", to: "s3" }, { from: "risk", to: "ddb" }, { from: "risk", to: "bedrock" },
  { from: "subs", to: "sns" }, { from: "subs", to: "ddb" }, { from: "sns", to: "email" },
  { from: "eb15", to: "poller" }, { from: "poller", to: "rail" }, { from: "poller", to: "ddb" }, { from: "poller", to: "sns" },
  { from: "eb3", to: "fc" }, { from: "fc", to: "meteo" }, { from: "fc", to: "ddb" }, { from: "ddb", to: "cw" },
];

const FLOWS: Record<string, { label: string; text: string; path: string[] }> = {
  risk: { label: "Check a journey", text: "The browser calls API Gateway; the Risk Lambda reads the pinned model from S3 and cached live and forecast data from DynamoDB, then answers with its evidence level and data ages.", path: ["user", "amplify", "apigw", "risk", "ddb", "s3"] },
  poll: { label: "15-minute poll", text: "EventBridge wakes the poller. A conditional DynamoDB update reserves quota before every RailRadar call; readings land in live_status with their report time.", path: ["eb15", "poller", "ddb", "rail"] },
  alert: { label: "Send an alert", text: "On new evidence the poller steps each subscription's state machine; a conditional write records the alert id before SNS publishes to that subscription's own topic.", path: ["eb15", "poller", "ddb", "sns", "email"] },
  forecast: { label: "Forecast refresh", text: "Every 3 hours the ingest fetches 48 hours for six corridor points; partial refreshes are stored as partial and the previous complete one is used.", path: ["eb3", "fc", "meteo", "ddb"] },
  subscribe: { label: "Subscribe", text: "The Subscriptions Lambda creates a topic, subscribes the email and stores a salted hash. SNS sends its own confirmation email.", path: ["user", "amplify", "apigw", "subs", "sns", "email"] },
};

const W = 1180, H = 680, NW = 170, NH = 58;

export function Architecture() {
  const [flow, setFlow] = useState<keyof typeof FLOWS>("risk");
  const [sel, setSel] = useState<string>("risk");
  const svgRef = useRef<SVGSVGElement>(null);
  const reduced = useReducedMotion();
  const nodeById = (id: string) => N.find((n) => n.id === id)!;
  const path = FLOWS[flow].path;
  const onPath = (e: Edge) => {
    const i = path.indexOf(e.from), j = path.indexOf(e.to);
    return i >= 0 && j >= 0 && Math.abs(i - j) === 1;
  };
  const center = (n: Node) => ({ x: n.x + (n.w ?? NW) / 2, y: n.y + NH / 2 });
  const edges = useMemo(() => E.map((e) => ({ ...e, a: center(nodeById(e.from)), b: center(nodeById(e.to)) })), []);

  useEffect(() => {
    if (!svgRef.current || reduced) return;
    const pulses = svgRef.current.querySelectorAll(".flow-pulse");
    const a = animate(pulses, { strokeDashoffset: [120, 0], duration: 1400, loop: true, ease: "linear", delay: stagger(120) });
    const nodes = svgRef.current.querySelectorAll(".node-on");
    const b = animate(nodes, { opacity: [0.4, 1], duration: 500, delay: stagger(160) });
    return () => { a.revert(); b.revert(); };
  }, [flow, reduced]);

  const selected = nodeById(sel);
  return (
    <section aria-labelledby="arch-h" className="flex flex-col gap-4">
      <div>
        <h2 id="arch-h" className="font-display text-2xl font-semibold tracking-tight">Under the hood: built on AWS</h2>
        <p className="mt-1 max-w-2xl text-sm text-steel">No passenger request calls an external service. Two schedules keep the caches fresh; the API only reads them. Trace a flow, or select a service.</p>
      </div>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Flow to trace">
        {Object.entries(FLOWS).map(([k, f]) => (
          <button key={k} role="radio" aria-checked={flow === k} onClick={() => setFlow(k as keyof typeof FLOWS)} className={cn("rounded-full border px-3 py-1.5 text-sm", flow === k ? "border-signal bg-signal/10 text-winter" : "border-line text-steel hover:text-winter")}>
            {f.label}
          </button>
        ))}
      </div>
      <p className="text-sm text-winter/90" aria-live="polite">{FLOWS[flow].text}</p>
      <div className="grid gap-4 xl:grid-cols-[1fr_300px]">
        <div className="overflow-x-auto rounded-xl border border-line bg-obsidian p-2">
          <svg ref={svgRef} viewBox={`-10 -20 ${W + 30} ${H + 40}`} className="min-w-[860px]" role="img" aria-label="AWS architecture diagram of Fog Mode">
            {edges.map((e, i) => {
              const on = onPath(e);
              const d = `M${e.a.x},${e.a.y} C${(e.a.x + e.b.x) / 2},${e.a.y} ${(e.a.x + e.b.x) / 2},${e.b.y} ${e.b.x},${e.b.y}`;
              return (
                <g key={i}>
                  <path d={d} fill="none" stroke={on ? "#E8AC72" : "#27313a"} strokeOpacity={on ? 0.45 : 1} strokeWidth={on ? 2.5 : 1.5} />
                  {on && <path className="flow-pulse" d={d} fill="none" stroke="#E8AC72" strokeWidth="3" strokeDasharray="14 106" strokeLinecap="round" />}
                </g>
              );
            })}
            {N.map((n) => {
              const on = path.includes(n.id);
              const w = n.w ?? NW;
              return (
                <g key={n.id} transform={`translate(${n.x},${n.y})`} className={cn("cursor-pointer", on && "node-on")} onClick={() => setSel(n.id)} role="button" tabIndex={0} aria-label={`${n.label}: ${n.sub}`} aria-pressed={sel === n.id} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setSel(n.id)}>
                  <rect width={w} height={NH} rx="10" fill={n.kind === "ext" ? "#0B1014" : "#161C22"} stroke={sel === n.id ? "#EAECE8" : on ? "#E8AC72" : n.kind === "ext" ? "#3a4651" : "#27313a"} strokeDasharray={n.kind === "ext" ? "5 4" : undefined} strokeWidth={sel === n.id ? 2 : 1.5} />
                  {n.kind === "aws" && <rect x="10" y="12" width="4" height="34" rx="2" fill="#E8AC72" opacity={on ? 1 : 0.35} />}
                  <text x={n.kind === "aws" ? 22 : 12} y="25" fill="#EAECE8" fontSize="13.5" fontWeight="600">{n.label}</text>
                  <text x={n.kind === "aws" ? 22 : 12} y="43" fill="#9BA5AD" fontSize="11.5">{n.sub}</text>
                </g>
              );
            })}
          </svg>
        </div>
        <aside aria-live="polite" className="rounded-xl border border-line bg-graphite p-4">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">{selected.kind === "ext" ? "External service" : selected.kind === "aws" ? "AWS service" : "Client"}</p>
          <p className="mt-1 font-display text-lg font-semibold">{selected.label}</p>
          <p className="text-xs text-steel">{selected.sub}</p>
          <p className="mt-3 text-sm leading-relaxed text-winter/90">{selected.detail}</p>
          <div className="mt-4 border-t border-line pt-3 text-xs text-steel">
            <p>Region ap-south-1 (Mumbai). One IAM role per function, scoped to its tables, bucket prefix and parameter. Secrets in SSM Parameter Store.</p>
          </div>
        </aside>
      </div>
    </section>
  );
}
