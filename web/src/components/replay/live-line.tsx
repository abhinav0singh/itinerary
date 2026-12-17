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
  let s = (r.stops ?? []).filter((x) => x.leg === leg);
  // Trim each leg at the change station: leg 1 ends there, leg 2 starts there.
  const ci = s.findIndex((x) => x.station === r.journey.change);
  if (ci >= 0) s = leg === 1 ? s.slice(0, ci + 1) : s.slice(ci);
  const leg1 = r.journey.legs.find((l) => l.leg === leg);
  if (leg1 && leg === 1) {
    const fi = s.findIndex((x) => x.station === leg1.from);
    if (fi > 0) s = s.slice(fi);
  }
  if (leg1 && leg === 2) {
    const ti = s.findIndex((x) => x.station === leg1.to);
    if (ti >= 0) s = s.slice(0, ti + 1);
  }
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
        {/* Track: sleepers + rails, change platform between the legs. */}
        <line x1={20} x2={W - 20} y1={TRACK_Y + 12} y2={TRACK_Y + 12} stroke="#34414b" strokeWidth="4" strokeDasharray="2 8" strokeLinecap="round" />
        <line x1={20} x2={W - 20} y1={TRACK_Y + 8.5} y2={TRACK_Y + 8.5} stroke="#73808a" strokeWidth="1.4" />
        <line x1={20} x2={W - 20} y1={TRACK_Y + 15.5} y2={TRACK_Y + 15.5} stroke="#73808a" strokeWidth="1.4" />
        <rect x={LEG1[1] - 6} y={TRACK_Y + 21} width={LEG2[0] - LEG1[1] + 12} height="6" rx="2" fill="#28343d" stroke="#64737c" strokeWidth=".8" />

        {[...s1, ...s2].map((p) => (
          <g key={`${p.leg}${p.code}`}>
            <circle cx={p.x} cy={TRACK_Y + 12} r="3.2" fill="#fbf8f0" stroke="#545b63" strokeWidth="1.2">
              <title>{p.name}</title>
            </circle>
          </g>
        ))}
        {ends.map((p, i) => (
          <text key={i} x={i === 1 ? (LEG1[1] + LEG2[0]) / 2 : p.x} y={TRACK_Y + 45} textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"} fontSize="15" fill="#f3f5ef" fontWeight="600" paintOrder="stroke" stroke="#11181e" strokeWidth="6" strokeLinejoin="round">
            {p.name}
          </text>
        ))}
        <text x={(LEG1[1] + LEG2[0]) / 2} y={TRACK_Y + 65} textAnchor="middle" fontSize="12" fill="#aab6bd" fontWeight="500" paintOrder="stroke" stroke="#11181e" strokeWidth="5" strokeLinejoin="round">
          {t("line.changeHere")}
        </text>

        <g ref={g2}>
          <g transform={`translate(0 ${TRACK_Y - 12})`}>
            <g transform="scale(1.25) translate(-35 0)">
              <MiniTrain y={0} coaches={2} headlight={false} />
            </g>
          </g>
          <rect x={-164} y={TRACK_Y - 40} width="154" height="23" rx="7" fill="#11181e" stroke="#33414b" />
          <circle cx={-152} cy={TRACK_Y - 28.5} r="3" fill="#91b1c2" />
          <text x={-144} y={TRACK_Y - 25} textAnchor="start" fontSize="10.5" fill="#d9e3e5" fontWeight="500" letterSpacing=".3">
            TRAIN {replay.journey.legs.find((l) => l.leg === 2)?.train ?? "2"}
          </text>
        </g>
        <g ref={g1}>
          <g transform={`translate(0 ${TRACK_Y - 12})`}>
            <g transform="scale(1.25) translate(-35 0)">
              <MiniTrain y={0} coaches={2} headlight={false} />
            </g>
          </g>
          <rect x={-164} y={TRACK_Y - 40} width="154" height="23" rx="7" fill="#11181e" stroke="#33414b" />
          <circle cx={-152} cy={TRACK_Y - 28.5} r="3" fill="#e3a38d" />
          <text x={-144} y={TRACK_Y - 25} textAnchor="start" fontSize="10.5" fill="#f0ddd6" fontWeight="500" letterSpacing=".3">
            {replay.journey.legs.find((l) => l.leg === 1)?.train ?? "1"} · {d1 === null ? t("line.noReport") : d1 > 0 ? t("line.late", { n: d1 }) : t("line.onTime")}
          </text>
        </g>
      </svg>
      <p className="px-5 pb-4 text-xs text-steel">{t("line.note")}</p>
    </section>
  );
}
