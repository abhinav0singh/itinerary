"use client";
/**
 * A small Indian train (WAP-7 style loco + LHB coaches) that runs down the page as you scroll.
 * The track weaves through the page margins and crosses over between sections, passing
 * yellow station boards on the way (Delhi → Kanpur → Varanasi → Patna). Opaque sections act as tunnels.
 *
 * Scroll progress drives an Anime.js animation (1:1 scroll sync); each car is placed on the SVG path
 * with getPointAtLength. Reduced motion: the train stays parked at the first station. The decoration
 * is omitted when the viewport is too narrow to give the track room beside the content.
 */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { animate, onScroll } from "animejs";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

type Geo = { w: number; h: number; path: string; stations: { x: number; y: number; en: string; hi: string; side: "l" | "r" }[]; fog: { x: number; y: number; r: number }[]; narrow: boolean };

const CARS = [
  { kind: "loco", len: 46 },
  { kind: "coach", len: 40 },
  { kind: "coach", len: 40 },
  { kind: "coach", len: 40 },
] as const;
const GAP = 3;

function build(root: HTMLElement): Geo {
  const w = root.clientWidth;
  const h = root.scrollHeight;
  const content = Math.min(1152, w); // max-w-6xl
  const gutter = (w - content) / 2;
  const narrow = gutter < 96;
  const xR = narrow ? w - 9 : w - gutter / 2;
  const xL = narrow ? w - 9 : gutter / 2;
  const top = (el: Element) => (el as HTMLElement).getBoundingClientRect().top - root.getBoundingClientRect().top;
  const crossings = narrow ? [] : [...root.querySelectorAll("[data-cross]")].map(top).filter((y) => y > 200 && y < h - 120);
  const y0 = 90;
  const yEnd = h - 40;
  let side: "r" | "l" = "r";
  const x = () => (side === "r" ? xR : xL);
  let d = `M ${x()} ${y0}`;
  for (const c of crossings) {
    const a = x();
    side = side === "r" ? "l" : "r";
    const b = x();
    d += ` L ${a} ${c - 46} C ${a} ${c}, ${b} ${c}, ${b} ${c + 46}`;
  }
  d += ` L ${x()} ${yEnd}`;
  // Station boards beside the track at each section marked data-station.
  const sides: ("l" | "r")[] = [];
  let s: "l" | "r" = "r";
  const crossYs = [...crossings];
  const stations = [...root.querySelectorAll<HTMLElement>("[data-station]")].map((el) => {
    const y = Math.max(y0 + 60, top(el) + 40);
    s = crossYs.filter((c) => c < y).length % 2 === 0 ? "r" : "l";
    sides.push(s);
    const [en, hi] = (el.dataset.station ?? "|").split("|");
    return { x: s === "r" ? xR : xL, y, en, hi, side: s };
  });
  const fog = [...root.querySelectorAll<HTMLElement>("[data-fog]")].map((el, i) => {
    const y = top(el) + el.offsetHeight / 2;
    const fx = crossYs.filter((c) => c < y).length % 2 === 0 ? xR : xL;
    return { x: fx, y, r: 70 + (i % 2) * 30 };
  });
  return { w, h, path: d, stations, fog, narrow };
}

function Loco() {
  // Drawn pointing right (+x), centred on its own middle.
  return (
    <g>
      <rect x="-23" y="-7" width="46" height="14" rx="3" fill="#a9402b" />
      <path d="M17 -7 h3 a3 3 0 0 1 3 3 v8 a3 3 0 0 1 -3 3 h-3 z" fill="#7d2e1f" />
      <rect x="-21" y="-1.2" width="38" height="2.4" fill="#f3e7cf" />
      <rect x="-12" y="-5" width="7" height="3" rx="0.6" fill="#1a1c22" opacity="0.8" />
      <rect x="2" y="-5" width="7" height="3" rx="0.6" fill="#1a1c22" opacity="0.8" />
      <circle cx="22.5" cy="0" r="1.6" fill="#fff6dc" />
      {[-14, 14].map((x) => <Wheel key={x} x={x} />)}
    </g>
  );
}
function Coach() {
  return (
    <g>
      <rect x="-20" y="-6.5" width="40" height="13" rx="2.5" fill="#436a83" />
      <rect x="-18" y="-1" width="36" height="2" fill="#f3e7cf" />
      {[-14, -7, 0, 7, 14].map((x) => (
        <rect key={x} x={x - 2} y="-5" width="4" height="2.6" rx="0.5" fill="#f3e7cf" opacity="0.9" />
      ))}
      {[-13, 13].map((x) => <Wheel key={x} x={x} />)}
    </g>
  );
}

function Wheel({ x }: { x: number }) {
  return (
    <g data-wheel data-cx={x} data-cy="6.5" transform={`rotate(0 ${x} 6.5)`}>
      <circle cx={x} cy="6.5" r="2.6" fill="#1a1c22" />
      <circle cx={x} cy="6.5" r="0.8" fill="#f3e7cf" />
    </g>
  );
}

export function ScrollTrain({ rootId }: { rootId: string }) {
  const [geo, setGeo] = useState<Geo | null>(null);
  const pathRef = useRef<SVGPathElement>(null);
  const carRefs = useRef<(SVGGElement | null)[]>([]);
  const glowRef = useRef<SVGCircleElement>(null);
  const reduced = useReducedMotion();

  useLayoutEffect(() => {
    const root = document.getElementById(rootId);
    if (!root) return;
    let raf = 0;
    const update = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => setGeo(build(root)));
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(root);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [rootId]);

  useEffect(() => {
    const path = pathRef.current;
    const root = document.getElementById(rootId);
    if (!geo || !path || !root) return;
    const total = path.getTotalLength();
    const scale = 1.7;
    const trainLen = (CARS.reduce((t, c) => t + c.len + GAP, 0) - GAP) * scale;
    const place = (p: number) => {
      // Head of the train; cars follow behind along the path.
      let at = trainLen + p * (total - trainLen) - (CARS[0].len / 2) * scale;
      CARS.forEach((car, i) => {
        if (i > 0) at -= ((CARS[i - 1].len + car.len) / 2 + GAP) * scale;
        const l = Math.min(Math.max(at, 0), total);
        const a = path.getPointAtLength(Math.max(l - 1, 0));
        const b = path.getPointAtLength(Math.min(l + 1, total));
        const c = path.getPointAtLength(l);
        const ang = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
        carRefs.current[i]?.setAttribute("transform", `translate(${c.x} ${c.y}) rotate(${ang}) scale(${scale})`);
        carRefs.current[i]?.querySelectorAll<SVGGElement>("[data-wheel]").forEach((wheel) => {
          const cx = Number(wheel.getAttribute("data-cx"));
          const cy = Number(wheel.getAttribute("data-cy"));
          const rotation = ((l / 3) * 180 / Math.PI) % 360;
          wheel.setAttribute("transform", `rotate(${rotation} ${cx} ${cy})`);
        });
        if (i === 0 && glowRef.current) {
          const r = (ang * Math.PI) / 180;
          glowRef.current.setAttribute("cx", String(c.x + Math.cos(r) * 30 * scale));
          glowRef.current.setAttribute("cy", String(c.y + Math.sin(r) * 30 * scale));
        }
      });
    };
    const startP = 0;
    place(startP);
    if (reduced) return;
    const state = { p: 0 };
    const a = animate(state, {
      p: [0, 1],
      ease: "linear",
      duration: 1000,
      onUpdate: () => place(state.p),
      autoplay: onScroll({ target: root, enter: { target: "top", container: "top" }, leave: { target: "bottom", container: "bottom" }, sync: true }),
    });
    return () => {
      a.revert();
    };
  }, [geo, reduced, rootId]);

  if (!geo || geo.narrow) return null;
  return (
    <svg className="pointer-events-none absolute inset-0 z-0" width={geo.w} height={geo.h} viewBox={`0 0 ${geo.w} ${geo.h}`} aria-hidden>
      <defs>
        <radialGradient id="st-fog">
          <stop offset="0" stopColor="#c9ced8" stopOpacity="0.75" />
          <stop offset="1" stopColor="#c9ced8" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="st-glow">
          <stop offset="0" stopColor="#fff3d6" stopOpacity="0.9" />
          <stop offset="1" stopColor="#fff3d6" stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* track: sleepers, then a double rail drawn as a wide ink stroke with a paper stroke inside */}
      <path d={geo.path} fill="none" stroke="#d3c8b0" strokeWidth="24" strokeDasharray="3.5 8" />
      <path d={geo.path} fill="none" stroke="#545b63" strokeWidth="16" />
      <path ref={pathRef} d={geo.path} fill="none" stroke="#f3eee2" strokeWidth="12.5" />

      {!geo.narrow &&
        geo.stations.map((s) => (
          <g key={s.en} transform={`translate(${s.x + (s.side === "r" ? -64 : 18)} ${s.y})`}>
            <rect x="0" y="0" width="46" height="1" fill="none" />
            <line x1="8" y1="26" x2="8" y2="44" stroke="#545b63" strokeWidth="2" />
            <line x1="38" y1="26" x2="38" y2="44" stroke="#545b63" strokeWidth="2" />
            <rect x="0" y="0" width="46" height="28" rx="2" fill="#e2b84a" stroke="#1a1c22" strokeWidth="1.2" />
            <text x="23" y="11" textAnchor="middle" fontSize="8" fontWeight="700" fill="#1a1c22">{s.hi}</text>
            <text x="23" y="22" textAnchor="middle" fontSize="6.5" fontWeight="700" letterSpacing="0.3" fill="#1a1c22">{s.en.toUpperCase()}</text>
          </g>
        ))}

      <circle ref={glowRef} r="26" fill="url(#st-glow)" />
      {CARS.map((c, i) => (
        <g key={i} ref={(el) => { carRefs.current[i] = el; }}>
          {c.kind === "loco" ? <Loco /> : <Coach />}
        </g>
      ))}
      {/* fog drifts over the track, so the train runs through it */}
      {geo.fog.map((f, i) => <ellipse key={i} cx={f.x} cy={f.y} rx={f.r} ry={f.r * 0.55} fill="url(#st-fog)" />)}
    </svg>
  );
}
