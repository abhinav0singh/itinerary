"use client";
import { useEffect, useState } from "react";
import { Activity, CloudFog, Database, Gauge, RadioTower, Server } from "lucide-react";
import { api } from "@/lib/api";
import type { Health } from "@/lib/contracts";
import { humanAge, istStamp } from "@/lib/time";
import { cn } from "@/lib/utils";

type Tone = "ok" | "warn" | "bad" | "idle";
const dot: Record<Tone, string> = { ok: "bg-reliable", warn: "bg-medium", bad: "bg-disruption", idle: "bg-steel/50" };

function Tile({ icon, title, value, sub, tone }: { icon: React.ReactNode; title: string; value: string; sub?: string; tone: Tone }) {
  return (
    <div className="rounded-xl border border-line bg-graphite p-4">
      <div className="flex items-center justify-between text-xs uppercase tracking-[0.14em] text-steel">
        <span className="flex items-center gap-2">
          {icon}
          {title}
        </span>
        <span className={cn("size-2 rounded-full", dot[tone])} aria-hidden />
      </div>
      <p className="mt-3 font-display text-lg font-semibold text-winter">{value}</p>
      {sub && <p className="mt-1 text-xs text-steel">{sub}</p>}
    </div>
  );
}

/** Live readout of GET /v1/health: proves the AWS stack is up and shows data budgets. */
export function LiveStatus() {
  const [h, setH] = useState<Health | null>(null);
  const [src, setSrc] = useState<string>("");
  const [down, setDown] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .health()
        .then((r) => alive && (setH(r.data), setSrc(r.source), setDown(false)))
        .catch(() => alive && setDown(true));
    load();
    const id = setInterval(load, 30_000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const rr = h?.feeds.railradar;
  const fc = h?.feeds.forecast;
  const tt = h?.feeds.timetable;
  const q = rr?.quota;
  const mUsed = q?.month_used ?? 0;
  const mLim = Math.max(1, q?.month_limit ?? 1);
  return (
    <section aria-labelledby="live-h" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-steel">Live system</p>
          <h2 id="live-h" className="mt-1 font-display text-2xl font-semibold tracking-tight">Running on AWS right now</h2>
        </div>
        <p className="text-xs text-steel">
          {down ? "Health check unreachable" : h ? `GET /v1/health · ${istStamp(h.now)}${src === "mock" ? " · synthetic fixtures" : ""}` : "Checking…"}
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Tile
          icon={<Server className="size-3.5" />}
          title="API · Lambda"
          tone={down ? "bad" : !h ? "idle" : h.status === "ok" ? "ok" : "warn"}
          value={down ? "Unreachable" : h ? (h.status === "ok" ? "Healthy" : "Up, degraded") : "…"}
          sub={h ? `deploy ${h.deploy_commit ?? "unknown"}` : undefined}
        />
        <Tile
          icon={<Activity className="size-3.5" />}
          title="Model"
          tone={!h ? "idle" : h.model_loaded ? "ok" : "bad"}
          value={h ? h.model_version : "…"}
          sub={h ? `${h.model_loaded ? "loaded" : "not loaded"} · shows up to: ${h.evidence_cap ?? "probability"}` : undefined}
        />
        <Tile
          icon={<RadioTower className="size-3.5" />}
          title="Live running feed"
          tone={!rr ? "idle" : rr.status === "ok" ? "ok" : rr.status === "not_configured" ? "idle" : "warn"}
          value={rr ? (rr.status === "ok" ? `Fresh, ${humanAge(rr.age_min)} old` : rr.status.replace("_", " ")) : "…"}
          sub={q ? `calls today ${q.used_scheduled}/${q.limit_scheduled} scheduled · ${q.used_ondemand}/${q.limit_ondemand} on demand · month ${q.month_used}/${q.month_limit}` : undefined}
        />
        <Tile
          icon={<CloudFog className="size-3.5" />}
          title="Fog forecast"
          tone={!fc ? "idle" : fc.freshness === "fresh" ? "ok" : fc.freshness === "aging" ? "warn" : "bad"}
          value={fc ? (fc.status === "unavailable" ? "Unavailable" : `${fc.points} points · ${fc.freshness}`) : "…"}
          sub={fc?.last_complete_refresh_at ? `refreshed ${istStamp(fc.last_complete_refresh_at)}` : "EventBridge refresh pending"}
        />
        <Tile
          icon={<Database className="size-3.5" />}
          title="Timetable · S3"
          tone={!tt ? "idle" : tt.version ? "ok" : "warn"}
          value={tt?.version ?? "Not loaded"}
          sub={tt?.loaded_at ? `loaded ${istStamp(tt.loaded_at)}` : undefined}
        />
        <Tile icon={<Gauge className="size-3.5" />} title="Budget guard" tone={q ? (mUsed / mLim > 0.8 ? "warn" : "ok") : "idle"} value={q ? `${Math.round((mUsed / mLim) * 100)}% of monthly calls` : "…"} sub="Polling stops before the free quota runs out" />
      </div>
    </section>
  );
}
