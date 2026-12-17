"use client";
/**
 * Geographic corridor map (E01): stations placed by latitude/longitude on a monochrome schematic
 * basemap. No tiles are fetched, so there is no tile licence to manage; MapLibre can replace this
 * later behind the same props. Fog risk is drawn only at the stations the API names (E02): never
 * as invented visibility contours.
 */
import { useEffect, useRef } from "react";
import { animate, stagger, svg as animeSvg } from "animejs";
import type { Station } from "@/lib/corridor";
import { CORRIDOR_LINE, LUCKNOW_SPUR } from "@/lib/mock/reference";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { BASEMAP_RIVERS, BASEMAP_STATES } from "@/content/basemap";
import { cn } from "@/lib/utils";

const BOUNDS = { minLon: 76.8, maxLon: 85.6, minLat: 24.9, maxLat: 29.1 };
const W = 1000;
const H = Math.round((W * (BOUNDS.maxLat - BOUNDS.minLat)) / ((BOUNDS.maxLon - BOUNDS.minLon) * Math.cos((27 * Math.PI) / 180)));

export const project = (lat: number, lon: number) => ({
  x: ((lon - BOUNDS.minLon) / (BOUNDS.maxLon - BOUNDS.minLon)) * W,
  y: ((BOUNDS.maxLat - lat) / (BOUNDS.maxLat - BOUNDS.minLat)) * H,
});

export type MapLeg = { codes: string[]; tone: "leg1" | "leg2" | "alt" };

export function CorridorMap({
  stations, legs = [], transfer, fogAt, selected, onSelect, className, animateRoute = true,
}: {
  stations: Station[]; legs?: MapLeg[]; transfer?: string; fogAt?: { code: string; band: "low" | "medium" | "high" }[]; selected?: string | null; onSelect?: (code: string) => void; className?: string; animateRoute?: boolean;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const reduced = useReducedMotion();
  const pos = (code: string) => {
    const s = stations.find((x) => x.code === code);
    return s && Number.isFinite(s.lat) ? project(s.lat, s.lon) : null;
  };
  const path = (codes: string[]) =>
    codes
      .map(pos)
      .filter(Boolean)
      .map((p, i) => `${i ? "L" : "M"}${p!.x.toFixed(1)},${p!.y.toFixed(1)}`)
      .join(" ");

  // Route drawing with Anime.js (the workspace's one restrained motion).
  const legKey = legs.map((l) => l.codes.join("-")).join("|");
  useEffect(() => {
    if (!ref.current || reduced || !animateRoute) return;
    const drawables = animeSvg.createDrawable(ref.current.querySelectorAll(".route-draw"));
    const a = animate(drawables, { draw: ["0 0", "0 1"], duration: 1100, ease: "inOutQuad", delay: stagger(450) });
    return () => {
      a.revert();
    };
  }, [legKey, reduced, animateRoute]);

  useEffect(() => {
    const svgEl = ref.current;
    if (!svgEl || reduced) return;
    const route = svgEl.querySelector<SVGPathElement>('[data-leg="leg1"]');
    const train = svgEl.querySelector<SVGGElement>("[data-map-train]");
    const anims: { revert: () => unknown }[] = [];
    if (route && train) {
      const len = route.getTotalLength();
      const st = { p: 0 };
      train.setAttribute("opacity", "1");
      anims.push(
        animate(st, {
          p: [0, 1],
          duration: 9000,
          delay: 1200,
          ease: "inOutSine",
          loop: true,
          onUpdate: () => {
            const a = route.getPointAtLength(st.p * len);
            const b = route.getPointAtLength(Math.min(len, st.p * len + 2));
            const ang = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
            train.setAttribute("transform", `translate(${a.x} ${a.y}) rotate(${ang})`);
          },
        }),
      );
    }
    svgEl.querySelectorAll<SVGGElement>("[data-cloud]").forEach((c, i) => {
      const base = c.getAttribute("transform") ?? "";
      const st = { x: 0 };
      anims.push(
        animate(st, {
          x: [-18, 18],
          duration: 7000 + i * 1300,
          ease: "inOutSine",
          alternate: true,
          loop: true,
          onUpdate: () => c.setAttribute("transform", `${base} translate(${st.x} 0)`),
        }),
      );
    });
    return () => anims.forEach((a) => a.revert());
  }, [legKey, reduced]);

  const labelled = new Set([...CORRIDOR_LINE.filter((c) => stations.find((s) => s.code === c)?.change_station), "NDLS", "PNBE", ...legs.flatMap((l) => [l.codes[0], l.codes[l.codes.length - 1]])]);

  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className={cn("h-full w-full", className)} role="img" aria-label="Map of the Delhi–Patna rail corridor with your route">
      <defs>
        <pattern id="grid" width="50" height="50" patternUnits="userSpaceOnUse">
          <path d="M50 0H0V50" fill="none" stroke="#D9D0BC" strokeOpacity="0.45" strokeWidth="1" />
        </pattern>
        <radialGradient id="fog-high">
          <stop offset="0" stopColor="#8A97A8" stopOpacity="0.45" />
          <stop offset="1" stopColor="#8A97A8" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="fog-medium">
          <stop offset="0" stopColor="#8A97A8" stopOpacity="0.28" />
          <stop offset="1" stopColor="#8A97A8" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="fog-low">
          <stop offset="0" stopColor="#8A97A8" stopOpacity="0.12" />
          <stop offset="1" stopColor="#8A97A8" stopOpacity="0" />
        </radialGradient>
        <filter id="map-fog" x="-50%" y="-100%" width="200%" height="300%">
          <feGaussianBlur stdDeviation="14" />
        </filter>
      </defs>
      {/* Basemap: states, Nepal and rivers (Natural Earth, public domain). */}
      <rect width={W} height={H} fill="#e9e3d3" />
      {BASEMAP_STATES.map((st) => (
        <path
          key={st.name}
          d={st.d}
          fill={st.nepal ? "#e2ddd0" : st.name === "Uttar Pradesh" || st.name === "Bihar" || st.name === "Delhi" ? "#f6f2e7" : "#efe9dc"}
          stroke="#c9bea6"
          strokeWidth="1.2"
          strokeDasharray={st.nepal ? "6 4" : "3 3"}
          strokeLinejoin="round"
        />
      ))}
      {BASEMAP_RIVERS.map((r, i) => (
        <path key={i} id={`river-${i}`} d={r.d} fill="none" stroke="#9db8c9" strokeWidth={r.major ? 3 : 1.6} strokeLinecap="round" strokeLinejoin="round" opacity="0.9" />
      ))}
      {BASEMAP_STATES.filter((st) => st.label && ["Uttar Pradesh", "Bihar", "Madhya Pradesh", "Uttarakhand"].includes(st.name)).map((st) => (
        <text key={`l${st.name}`} x={st.label![0]} y={st.label![1]} textAnchor="middle" fontSize="15" letterSpacing="4" fill="#a89d86" style={{ textTransform: "uppercase" }}>
          {st.name}
        </text>
      ))}
      <text x={W * 0.66} y={150} textAnchor="middle" fontSize="15" letterSpacing="4" fill="#a89d86">
        NEPAL
      </text>

      {/* Base network */}
      <path d={path(CORRIDOR_LINE)} fill="none" stroke="#D9D0BC" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
      <path d={path(LUCKNOW_SPUR)} fill="none" stroke="#D9D0BC" strokeWidth="2.5" strokeDasharray="1 0" strokeLinejoin="round" />

      {/* Fog proxy only where the API names a point */}
      {fogAt?.map((f) => {
        const p = pos(f.code);
        if (!p) return null;
        const k = f.band === "high" ? 1.5 : f.band === "medium" ? 1.1 : 0.75;
        const o = f.band === "high" ? 0.6 : f.band === "medium" ? 0.42 : 0.26;
        return (
          <g key={f.code} data-cloud transform={`translate(${p.x} ${p.y})`} filter="url(#map-fog)" fill="#8A97A8" opacity={o}>
            <ellipse cx={-30 * k} cy={-6 * k} rx={70 * k} ry={22 * k} />
            <ellipse cx={34 * k} cy={4 * k} rx={64 * k} ry={20 * k} />
            <ellipse cx={0} cy={18 * k} rx={90 * k} ry={18 * k} />
          </g>
        );
      })}

      {/* Selected legs */}
      {legs.map((l, i) =>
        l.tone === "alt" ? null : (
          <path key={`s${i}`} d={path(l.codes)} fill="none" stroke="#F6F2E7" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round" />
        ),
      )}
      {legs.map((l, i) => (
        <path
          key={i}
          data-leg={l.tone}
          className="route-draw"
          d={path(l.codes)}
          fill="none"
          stroke={l.tone === "leg1" ? "#1A1C22" : l.tone === "leg2" ? "#436A83" : "#3F6F57"}
          strokeWidth={l.tone === "alt" ? 4 : 6}
          strokeDasharray={l.tone === "alt" ? "10 8" : undefined}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ))}

      {legs.map((l, i) =>
        l.tone === "alt" ? null : (
          <path key={`c${i}`} d={path(l.codes)} fill="none" stroke="#F6F2E7" strokeWidth="1.4" strokeDasharray="7 7" strokeLinejoin="round" opacity="0.9" />
        ),
      )}

      {/* Your first train, running along leg 1 (decorative). */}
      {legs.some((l) => l.tone === "leg1") && (
        <g data-map-train opacity="0">
          <rect x="-22" y="-7" width="44" height="14" rx="4" fill="#A9402B" stroke="#F3EEE2" strokeWidth="2" />
          <rect x="6" y="-4" width="10" height="8" rx="1.5" fill="#F6EFDC" />
          <rect x="-16" y="-1.5" width="18" height="3" fill="#F6EFDC" opacity="0.8" />
        </g>
      )}

      {/* Stations */}
      {stations.map((s) => {
        const p = pos(s.code);
        if (!p) return null;
        const isT = s.code === transfer;
        const sel = s.code === selected;
        return (
          <g
            key={s.code}
            transform={`translate(${p.x},${p.y})`}
            className={onSelect ? "cursor-pointer" : undefined}
            onClick={() => onSelect?.(s.code)}
            role={onSelect ? "button" : undefined}
            tabIndex={onSelect ? 0 : undefined}
            aria-label={onSelect ? `${s.name} (${s.code})` : undefined}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect?.(s.code)}
          >
            {isT && <circle r="20" fill="none" stroke="#213A51" strokeOpacity="0.6" strokeWidth="2" className="animate-pulse-soft" />}
            {sel && <circle r="16" fill="none" stroke="#1A1C22" strokeWidth="2" />}
            <circle r={s.change_station ? 8 : 5} fill={isT ? "#213A51" : "#F3EEE2"} stroke={s.change_station ? "#1A1C22" : "#545B63"} strokeWidth="2.5" />
            {(labelled.has(s.code) || sel) && (
              <text y={s.code === "LKO" ? -16 : s.code === "LJN" ? -32 : 30} textAnchor="middle" fill={isT ? "#213A51" : "#1A1C22"} fontSize="17" fontWeight={isT ? 600 : 500} style={{ paintOrder: "stroke", stroke: "#F3EEE2", strokeWidth: 5 }}>
                {s.city === "Lucknow" && s.code !== "LKO" ? "" : s.city}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
