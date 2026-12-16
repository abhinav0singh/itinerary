"use client";
import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/misc";
import { cn } from "@/lib/utils";
import riskBand from "@/content/api-examples/risk.band.json";
import riskFacts from "@/content/api-examples/risk.facts.json";
import explainEn from "@/content/api-examples/explain.en.json";
import subscribe from "@/content/api-examples/subscribe.json";
import replays from "@/content/api-examples/replays.index.json";
import corridor from "@/content/api-examples/corridor.json";
import health from "@/content/api-examples/health.json";
import err422 from "@/content/api-examples/error.422.json";

type Endpoint = {
  method: "GET" | "POST" | "DELETE";
  path: string;
  title: string;
  note: string;
  request?: unknown;
  headers?: string;
  responses: { label: string; body: unknown }[];
};

const REQUEST = { date: "2026-12-18", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12560", leg2_train: "04403", lang: "en" };

// Example responses come from the backend's contract examples (synthetic trains). The one-time token is masked here.
const subscribeShown = { ...subscribe, unsubscribe_token: "<shown once; store it, it is not retrievable>" };
const corridorShown = { ...corridor, stations: corridor.stations.slice(0, 2), trains: corridor.trains.slice(0, 1), "…": "truncated for display" };

const ENDPOINTS: Endpoint[] = [
  { method: "POST", path: "/v1/journeys/risk", title: "Risk for a two-train journey", note: "Returns the evidence level first. miss_probability is present only when evidence_level is probability; otherwise read risk_band, or the facts alone.", request: REQUEST, responses: [{ label: "band", body: riskBand }, { label: "facts", body: riskFacts }, { label: "422", body: err422 }] },
  { method: "POST", path: "/v1/journeys/explain", title: "Plain-language explanation", note: "English or Hindi. Rewords only fields of the risk response; a deterministic template is the fallback.", request: { ...REQUEST, lang: "hi" }, responses: [{ label: "en", body: explainEn }] },
  { method: "POST", path: "/v1/subscriptions", title: "Subscribe an email to alerts", note: "Sends an AWS SNS confirmation email. Nothing is sent before it is confirmed. The token is returned once.", request: { journey: REQUEST, email: "you@example.com" }, responses: [{ label: "201", body: subscribeShown }] },
  { method: "GET", path: "/v1/subscriptions/{sub_id}", title: "Subscription status", note: "State, expiry and the alerts sent so far.", headers: "X-Subscription-Token: <token>", responses: [] },
  { method: "DELETE", path: "/v1/subscriptions/{sub_id}", title: "Unsubscribe", note: "Deletes the subscription's SNS topic and closes the record.", headers: "X-Subscription-Token: <token>", responses: [] },
  { method: "GET", path: "/v1/replays", title: "Historical replays", note: "Replays declared before their outcome was looked at.", responses: [{ label: "200", body: replays }] },
  { method: "GET", path: "/v1/corridor", title: "Stations and trains", note: "What the planner may offer, from the verified timetable.", responses: [{ label: "200", body: corridorShown }] },
  { method: "GET", path: "/v1/health", title: "Feed ages and model version", note: "Drives the freshness banner.", responses: [{ label: "200", body: health }] },
];

function CodeBlock({ code, label }: { code: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="relative">
      <Button
        variant="ghost"
        size="icon"
        className="absolute right-2 top-2 h-7 w-7"
        aria-label={`Copy ${label}`}
        onClick={() => navigator.clipboard?.writeText(code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1400); })}
      >
        {copied ? <Check className="text-reliable" /> : <Copy />}
      </Button>
      <pre className="max-h-80 overflow-auto rounded-lg border border-line bg-obsidian p-4 pr-12 font-mono text-xs leading-relaxed text-winter/90">
        <code>{code}</code>
      </pre>
    </div>
  );
}

const METHOD_TONE = { GET: "text-reliable", POST: "text-signal", DELETE: "text-disruption" } as const;

export function DeveloperApi() {
  const [sel, setSel] = useState(0);
  const [resp, setResp] = useState(0);
  const ep = ENDPOINTS[sel];
  const curl = [`curl -X ${ep.method} "$FOG_MODE_API${ep.path}"`, ep.headers && `  -H "${ep.headers}"`, ep.request !== undefined && `  -H "Content-Type: application/json" \\\n  -d '${JSON.stringify(ep.request)}'`].filter(Boolean).join(" \\\n");
  return (
    <div className="grid gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <ul className="grid content-start gap-1" role="listbox" aria-label="Endpoints">
        {ENDPOINTS.map((e, i) => (
          <li key={e.method + e.path}>
            <button
              role="option"
              aria-selected={i === sel}
              onClick={() => { setSel(i); setResp(0); }}
              className={cn("w-full rounded-lg px-3 py-2 text-left transition-colors", i === sel ? "bg-graphite-2 text-winter" : "text-steel hover:bg-graphite hover:text-winter")}
            >
              <span className={cn("mr-2 font-mono text-[11px] font-semibold", METHOD_TONE[e.method])}>{e.method}</span>
              <span className="font-mono text-xs">{e.path}</span>
              <span className="mt-0.5 block text-xs text-steel">{e.title}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="min-w-0 space-y-4">
        <div>
          <h3 className="font-display text-xl font-semibold">{ep.title}</h3>
          <p className="mt-1 text-sm text-winter/80">{ep.note}</p>
        </div>
        <CodeBlock code={curl} label="request" />
        {ep.responses.length > 0 && (
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="text-xs text-steel">Example response</span>
              {ep.responses.map((r, i) => (
                <button key={r.label} onClick={() => setResp(i)} className={cn("rounded-full border px-2.5 py-0.5 font-mono text-[11px]", i === resp ? "border-signal/60 text-signal" : "border-line text-steel hover:text-winter")}>
                  {r.label}
                </button>
              ))}
              <Badge tone="neutral">synthetic trains</Badge>
            </div>
            <CodeBlock code={JSON.stringify(ep.responses[resp]?.body, null, 2)} label="response" />
          </div>
        )}
      </div>
      <Callout className="lg:col-span-2" title="No public keys yet">
        The API serves this web app, throttled at the gateway. Partner keys on a usage plan are planned, not offered. Examples use synthetic trains and are not results.
      </Callout>
    </div>
  );
}
