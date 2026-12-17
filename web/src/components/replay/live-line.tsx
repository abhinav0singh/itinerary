"use client";

import { animate } from "animejs";
import { useT } from "@/lib/i18n";
import { useEffect, useMemo, useRef } from "react";
import { MiniTrain } from "@/components/landing/scenes";
import type { ReplayResponse } from "@/lib/contracts/replay";
import type { ReplaySnapshot } from "@/lib/replay/snapshot";
import { stationName } from "@/lib/mock/reference";
import { toMs } from "@/lib/time";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

/**
 * The replay at a glance: the line from start to end, both trains where the
 * app believes they are at τ (timetable + latest report the app had), and the
 * time left to change. Only facts available at τ; no prediction.
 */

const W = 1000;
const PAD = 160;
const TRACK_Y = 64;
const LEG1 = [PAD, 480] as const;
const LEG2 = [560, W - 40] as const;

type Pt = { code: string; name: string; at: number; x: number; leg: 1 | 2 };

function legStops(r: ReplayResponse, leg: 1 | 2, span: readonly [number, number]): Pt[] {
  const s = (r.stops ?? []).filter((x) => x.leg === leg);
  const times = s.map((x) => toMs((x.sched_dep ?? x.sched_arr)!));
  const t0 = times[0];
  const t1 = times[times.length - 1];
  return s.map((x, i) => ({
    code: x.station,
    name: x.name ?? stationName(x.station),
    at: times[i],
    leg,
    x: t1 > t0 ? span[0] + ((times[i] - t0) / (t1 - t0)) * (span[1] - span[0]) : span[0],
  }));
}

/** x on the line for a train running `delay` minutes late at time tau. */
function trainX(stops: Pt[], tau: number, delay: number): number {
  if (!stops.length) return 0;
  const eff = tau - delay * 60_000;
  if (eff <= stops[0].at) return stops[0].x;
  for (let i = 1; i < stops.length; i++) {
    if (eff <= stops[i].at) {
      const a = stops[i - 1];
      const b = stops[i];
      return a.x + ((eff - a.at) / Math.max(1, b.at - a.at)) * (b.x - a.x);
    }
  }
  return stops[stops.length - 1].x;
}

function useGlide(x: number) {
  const ref = useRef<SVGGElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduced) {
      el.setAttribute("transform", `translate(${x} 0)`);
      return;
    }
    const state = { x: Number(el.dataset.x ?? x) };
    const a = animate(state, {
      x,
      duration: 650,
      ease: "outCubic",
      onUpdate: () => {
        el.setAttribute("transform", `translate(${state.x} 0)`);
        el.dataset.x = String(state.x);
      },
    });
    return () => {
      a.pause();
    };
  }, [x, reduced]);
  return ref;
}

export function LiveLine({ replay, snap }: { replay: ReplayResponse; snap: ReplaySnapshot }) {
  const t = useT();
  const s1 = useMemo(() => legStops(replay, 1, LEG1), [replay]);
  const s2 = useMemo(() => legStops(replay, 2, LEG2), [replay]);
  const feed = snap.frame?.feed ?? [];
  const d1 = feed.find((f) => f.leg === 1)?.delay_min ?? null;
  const d2 = feed.find((f) => f.leg === 2)?.delay_min ?? null;
  const x1 = trainX(s1, snap.tau, d1 ?? 0);
  const x2 = trainX(s2, snap.tau, d2 ?? 0);
  const g1 = useGlide(x1);
  const g2 = useGlide(x2);

  const sched = replay.journey.scheduled_slack_min;
  const need = replay.journey.min_connection_min;
  const outcome = snap.ended ? snap.frame?.outcome ?? null : null;
  const left = outcome ? outcome.margin_min : Math.round(sched - Math.max(0, d1 ?? 0) + Math.max(0, d2 ?? 0));
  const tone = outcome ? (outcome.connection === "connected" ? "ok" : "bad") : left >= need + 15 ? "ok" : left >= need ? "warn" : "bad";
  const changeName = s1[s1.length - 1]?.name ?? stationName(replay.journey.change);
  const fill = Math.max(0, Math.min(1, left / Math.max(sched, 1)));
  const toneCls = { ok: "text-reliable", warn: "text-medium", bad: "text-disruption" }[tone];
  const toneBg = { ok: "bg-reliable", warn: "bg-medium", bad: "bg-disruption" }[tone];
  const word = outcome ? t(outcome.connection === "connected" ? "line.made" : "line.missed") : t(({ ok: "line.ok", warn: "line.warn", bad: "line.bad" } as const)[tone]);
  const ends = [s1[0], s1[s1.length - 1], s2[s2.length - 1]].filter(Boolean);
  const before2 = s2.length > 0 && snap.tau < s2[0].at + Math.max(0, d2 ?? 0) * 60_000;

  return (
    <section aria-label="Where the trains are" className="overflow-hidden rounded-xl border border-line bg-graphite">
      <div className="flex flex-wrap items-end justify-between gap-3 px-5 pt-5">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-steel">{t("line.timeAt", { s: changeName })}</p>
          <p className="mt-1 font-display text-4xl font-semibold tabular">
            {left}
            <span className="ml-1 text-lg font-medium text-steel">{t("line.min")}</span>
            <span className="ml-3 text-base font-normal text-steel">{t("line.need", { n: need })}</span>
          </p>
        </div>
        <p className={cn("font-display text-2xl font-semibold", toneCls)}>{word}</p>
      </div>
      <div className="mx-5 mt-3 h-2 overflow-hidden rounded-full bg-graphite-2" aria-hidden>
        <div className={cn("h-full rounded-full transition-[width] duration-500", toneBg)} style={{ width: `${fill * 100}%` }} />
      </div>

      <svg viewBox={`0 0 ${W} 140`} className="mt-2 block w-full" role="img" aria-label={`First train ${d1 === null ? "has no report yet" : `${d1} min late`}. Second train ${before2 ? `waiting at ${changeName}` : "on its way"}.`}>
        <defs>
          <radialGradient id="beam">
            <stop offset="0" stopColor="#ffe7a3" stopOpacity="0.55" />
            <stop offset="1" stopColor="#ffe7a3" stopOpacity="0" />
          </radialGradient>
          <filter id="ll-blur" x="-20%" y="-80%" width="140%" height="260%">
            <feGaussianBlur stdDeviation="10" />
          </filter>
        </defs>

        {/* Track: sleepers + rails, change platform between the legs. */}
        <line x1={20} x2={W - 20} y1={TRACK_Y + 12} y2={TRACK_Y + 12} stroke="#d3c8b0" strokeWidth="13" strokeDasharray="2.5 6" />
        <line x1={20} x2={W - 20} y1={TRACK_Y + 8.5} y2={TRACK_Y + 8.5} stroke="#545b63" strokeWidth="1.6" />
        <line x1={20} x2={W - 20} y1={TRACK_Y + 15.5} y2={TRACK_Y + 15.5} stroke="#545b63" strokeWidth="1.6" />
        <rect x={LEG1[1] - 6} y={TRACK_Y + 21} width={LEG2[0] - LEG1[1] + 12} height="7" rx="1.5" fill="#d9d0bc" />

        {[...s1, ...s2].map((p) => (
          <g key={`${p.leg}${p.code}`}>
            <circle cx={p.x} cy={TRACK_Y + 12} r="3.2" fill="#fbf8f0" stroke="#545b63" strokeWidth="1.2">
              <title>{p.name}</title>
            </circle>
          </g>
        ))}
        {ends.map((p, i) => (
          <text key={i} x={i === 1 ? (LEG1[1] + LEG2[0]) / 2 : p.x} y={TRACK_Y + 44} textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"} fontSize="15" fill="#1a1c22" fontWeight="500">
            {p.name}
          </text>
        ))}
        <text x={(LEG1[1] + LEG2[0]) / 2} y={TRACK_Y + 62} textAnchor="middle" fontSize="12" fill="#545b63">
          {t("line.changeHere")}
        </text>

        {/* Fog drifting over the line. */}
        <g filter="url(#ll-blur)" fill="#c9ced8" opacity="0.55">
          <ellipse cx="260" cy={TRACK_Y + 4} rx="180" ry="18">
            <animate attributeName="cx" values="220;300;220" dur="14s" repeatCount="indefinite" />
          </ellipse>
          <ellipse cx="740" cy={TRACK_Y + 8} rx="160" ry="16">
            <animate attributeName="cx" values="780;700;780" dur="17s" repeatCount="indefinite" />
          </ellipse>
        </g>

        <g ref={g2}>
          <g transform={`translate(0 ${TRACK_Y - 12})`}>
            <g transform="scale(1.25) translate(-35 0)">
              <MiniTrain y={0} coaches={2} />
            </g>
          </g>
          <text x={-6} y={TRACK_Y - 22} textAnchor="end" fontSize="12" fill="#436a83" fontWeight="600">
            2 · {replay.journey.legs.find((l) => l.leg === 2)?.train}
          </text>
        </g>
        <g ref={g1}>
          <g transform={`translate(0 ${TRACK_Y - 12})`}>
            <g transform="scale(1.25) translate(-35 0)">
              <MiniTrain y={0} coaches={2} />
            </g>
          </g>
          <text x={-6} y={TRACK_Y - 22} textAnchor="end" fontSize="12" fill="#a9402b" fontWeight="600">
            1 · {d1 === null ? t("line.noReport") : d1 > 0 ? t("line.late", { n: d1 }) : t("line.onTime")}
          </text>
        </g>
      </svg>
      <p className="px-5 pb-4 text-xs text-steel">{t("line.note")}</p>
    </section>
  );
}
