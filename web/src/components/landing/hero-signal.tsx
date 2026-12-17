"use client";

import { animate, createTimeline, stagger } from "animejs";
import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

const RING = 2 * Math.PI * 169;
const TRACK_Y = 462;
const TRACK_START = 42;
const TRACK_END = 678;
const TRAIN_MIN_X = -44;
const TRAIN_MAX_X = 226;
const LOOP_START = TRACK_START - TRAIN_MAX_X;
const LOOP_END = TRACK_END - TRAIN_MIN_X;
const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));

type Point = { x: number; y: number };
type TrainParticle = Point & { r: number; color: string; opacity: number };

function createTrainParticles(): TrainParticle[] {
  const particles: TrainParticle[] = [];
  let seed = 941;
  const random = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  const add = (x: number, y: number, color: string, r = 1.08 + random() * 0.72, opacity = 0.62 + random() * 0.32) => {
    particles.push({ x: Number(x.toFixed(2)), y: Number(y.toFixed(2)), r: Number(r.toFixed(2)), color, opacity: Number(opacity.toFixed(2)) });
  };

  const coachColors = ["#aebbd0", "#929fc1", "#7d8aad", "#c5c9d1", "#737c9f"];
  for (const offset of [0, 66]) {
    for (let x = 1; x < 61; x += 2.55) {
      for (let y = -28; y < -10; y += 2.45) {
        const edge = x < 4 || x > 57;
        if (edge && (y < -21 || y > -15)) continue;
        const windowX = ((x - 8) % 10.8 + 10.8) % 10.8;
        const inWindow = y > -24.5 && y < -17 && windowX > 1.2 && windowX < 7.6;
        if (inWindow) {
          if (random() > 0.34) continue;
          add(offset + x, y, random() > 0.72 ? "#d2d1d5" : "#565a7c", 0.82, 0.5);
          continue;
        }
        add(offset + x, y, coachColors[Math.floor(random() * coachColors.length)]);
      }
      if (Math.round(x) % 6 < 3) add(offset + x, -30.2, "#c0c7d3", 1.02, 0.82);
    }
    for (let x = 5; x < 61; x += 2.8) add(offset + x, -9.5, "#7c829e", 0.96, 0.78);
  }

  // A low, tapered electric locomotive with a glass cab and fine warm detailing.
  for (let x = 0; x < 82; x += 2.35) {
    const absoluteX = 132 + x;
    const top = x < 58 ? -28 : -27 + (x - 58) * 0.3;
    for (let y = top; y < -9; y += 2.35) {
      if (x > 62 && x < 75 && y > -24 && y < -17) {
        if (random() > 0.28) continue;
        add(absoluteX, y, "#c6cad3", 0.86, 0.54);
        continue;
      }
      const colors = y < -23 ? ["#b798a0", "#c7a4a2", "#9a849d"] : ["#c18d82", "#a77c86", "#d0a992", "#83758f"];
      add(absoluteX, y, colors[Math.floor(random() * colors.length)]);
    }
    if (Math.round(x) % 5 < 2) add(absoluteX, -30, "#c0aeb9", 0.98, 0.76);
  }

  // Fine bogies, wheel rings and a restrained cluster of warm headlamp particles.
  for (const centerX of [12, 50, 78, 116, 143, 194, 207]) {
    for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 6) {
      add(centerX + Math.cos(angle) * 3, -2.5 + Math.sin(angle) * 3, "#b8c2d0", 1.02, 0.86);
    }
    add(centerX, -2.5, "#525977", 0.96, 0.92);
  }
  for (let i = 0; i < 7; i += 1) add(211 + random() * 5, -17 + random() * 3, i % 3 === 0 ? "#d6c89f" : "#b0a68e", 0.75 + random() * 0.7, 0.68);

  // A light wake of cool particles trails the last coach instead of a bright headlamp flare.
  for (let i = 0; i < 34; i += 1) {
    const x = -15 - random() * 18;
    const y = -27 + random() * 19;
    add(x, y, i % 3 === 0 ? "#a6a0c3" : "#6f769b", 0.55 + random() * 0.7, 0.18 + random() * 0.3);
  }

  return particles;
}

const TRAIN_PARTICLES = createTrainParticles();

function TrainStructure() {
  return (
    <g aria-hidden="true">
      {[0, 66].map((offset) => (
        <g key={offset} transform={`translate(${offset} 0)`}>
          <path d="M4 -30 H54 Q60 -30 61 -24 V-9 H1 V-25 Q1 -30 4 -30Z" fill="#8291b2" fillOpacity=".22" stroke="#b8c5d3" strokeOpacity=".55" strokeWidth=".72" />
          <path d="M4 -12.2 H59" stroke="#c1b2be" strokeOpacity=".7" strokeWidth=".72" />
          {[8, 18, 28, 38].map((x) => (
            <g key={x}>
              <rect x={x} y="-24.5" width="6.2" height="6.1" rx="1" fill="#252940" stroke="#bbc5d2" strokeOpacity=".62" strokeWidth=".52" />
              <path d={`M${x + 1} -23.5H${x + 5.2}`} stroke="#a8c1d1" strokeOpacity=".55" strokeWidth=".55" />
            </g>
          ))}
          <path d="M48 -27 V-10 M54 -27 V-10" stroke="#bbc2d0" strokeOpacity=".58" strokeWidth=".65" />
          <circle cx="52" cy="-18.5" r=".8" fill="#d2c0a8" fillOpacity=".78" />
          <path d="M3 -8.3 H59" stroke="#3d425e" strokeWidth="2.2" />
        </g>
      ))}

      <path d="M132 -28 H185 L199 -26 Q211 -24 216 -16 L218 -12 V-9 H132Z" fill="#a67e87" fillOpacity=".24" stroke="#d0a9a2" strokeOpacity=".68" strokeWidth=".82" />
      <path d="M190 -25 L202 -23.5 Q208 -22 211 -17 H190Z" fill="#292a40" stroke="#c9c8d0" strokeOpacity=".72" strokeWidth=".62" />
      <path d="M193 -23.5 H201 Q205 -22.5 207 -18 H193Z" fill="#a9c0cb" fillOpacity=".52" />
      <path d="M135 -12.2 H214" stroke="#d0b5ae" strokeOpacity=".68" strokeWidth=".76" />
      <path d="M132 -8.3 H215" stroke="#3d425e" strokeWidth="2.2" />

      <path d="M61 -13.8 H66 M127 -13.8 H132" stroke="#bbc3d0" strokeOpacity=".65" strokeWidth="1" />
      {[12, 50, 78, 116, 143, 194, 207].map((x) => (
        <g key={x}>
          <path d={`M${x - 8} -7 H${x + 8} L${x + 6} -4 H${x - 6}Z`} fill="#363a54" stroke="#828ba5" strokeOpacity=".64" strokeWidth=".55" />
          <circle cx={x} cy="-2.5" r="4" fill="#211f34" stroke="#a7b4c3" strokeOpacity=".78" strokeWidth=".65" />
          <circle cx={x} cy="-2.5" r="1.1" fill="#8d9cb0" fillOpacity=".75" />
        </g>
      ))}

      <circle cx="216" cy="-16" r="1.5" fill="#d7c9a4" fillOpacity=".9" />
      <circle cx="216" cy="-16" r="3.2" fill="none" stroke="#c6b89b" strokeOpacity=".3" strokeWidth=".6" />
    </g>
  );
}

function ParticleTrain({ pointer }: { pointer: { current: Point } }) {
  const train = useRef<SVGGElement>(null);
  const particles = useRef<Array<SVGCircleElement | null>>([]);
  const reduced = useReducedMotion();

  useEffect(() => {
    const group = train.current;
    if (!group) return;
    if (reduced) {
      group.setAttribute("transform", `translate(260 ${TRACK_Y})`);
      return;
    }

    // The train crosses the whole rail in one direction. It resets only after
    // every particle has left the clipped track window on the right.
    const motion = { x: LOOP_START };
    const animation = animate(motion, {
      x: [LOOP_START, LOOP_END],
      duration: 24000,
      ease: "linear",
      loop: true,
      onUpdate: () => {
        group.setAttribute("transform", `translate(${motion.x} ${TRACK_Y})`);
      },
    });

    const offsets = TRAIN_PARTICLES.map(() => ({ x: 0, y: 0, vx: 0, vy: 0 }));
    let frame = 0;
    let previous = 0;
    const updateParticles = (time: number) => {
      const dt = Math.min(1.5, (time - previous) / 16.67 || 1);
      previous = time;
      const trainX = motion.x;
      const mouseX = pointer.current.x - trainX;
      const mouseY = pointer.current.y - TRACK_Y;

      TRAIN_PARTICLES.forEach((particle, index) => {
        const node = particles.current[index];
        if (!node) return;
        const offset = offsets[index];
        const dx = particle.x - mouseX;
        const dy = particle.y - mouseY;
        const distance = Math.hypot(dx, dy);
        const influence = Math.max(0, 1 - distance / 42);
        const push = influence * 7;
        const targetX = distance > 0 ? dx / distance * push : 0;
        const targetY = distance > 0 ? dy / distance * push : 0;
        offset.vx += (targetX - offset.x) * 0.17 * dt;
        offset.vy += (targetY - offset.y) * 0.17 * dt;
        offset.vx *= Math.pow(0.72, dt);
        offset.vy *= Math.pow(0.72, dt);
        offset.x += offset.vx * dt;
        offset.y += offset.vy * dt;
        node.setAttribute("cx", String(particle.x + offset.x));
        node.setAttribute("cy", String(particle.y + offset.y));
      });
      frame = requestAnimationFrame(updateParticles);
    };
    frame = requestAnimationFrame(updateParticles);

    return () => {
      cancelAnimationFrame(frame);
      animation.cancel();
    };
  }, [pointer, reduced]);

  return (
    <g ref={train} transform={`translate(${LOOP_START} ${TRACK_Y})`} aria-hidden="true">
      <TrainStructure />
      {TRAIN_PARTICLES.map((particle, index) => (
        <circle
          key={index}
          ref={(node) => { particles.current[index] = node; }}
          cx={particle.x}
          cy={particle.y}
          r={particle.r}
          fill={particle.color}
          opacity={particle.opacity}
        />
      ))}
    </g>
  );
}

function riskTone(slack: number) {
  if (slack < 0) return { color: "#ff735f", label: "MISSED" };
  if (slack < 30) return { color: "#ffc66d", label: "TIGHT" };
  if (slack < 50) return { color: "#8ed6ae", label: "WATCH" };
  return { color: "#c8f36d", label: "ROOM TO CHANGE" };
}

export function HeroSignal() {
  const [delay, setDelay] = useState(0);
  const reduced = useReducedMotion();
  const gauge = useRef<SVGCircleElement>(null);
  const number = useRef<SVGTextElement>(null);
  const counter = useRef({ slack: 90 });
  const pointer = useRef<Point>({ x: -10000, y: -10000 });
  const tone = riskTone(90 - delay);

  useEffect(() => {
    if (!gauge.current || !number.current) return;
    const target = 90 - delay;
    const draw = (slack: number) => {
      const fraction = clamp(slack / 105, 0, 1);
      gauge.current?.setAttribute("stroke-dashoffset", String(RING * 0.75 * (1 - fraction)));
      if (number.current) number.current.textContent = slack < 0 ? `−${Math.abs(Math.round(slack))}` : String(Math.round(slack));
      counter.current.slack = slack;
    };
    if (reduced) {
      draw(target);
      return;
    }
    const from = counter.current.slack;
    const state = { slack: from };
    const a = animate(state, { slack: target, duration: 700, ease: "outQuart", onUpdate: () => draw(state.slack) });
    return () => { a.cancel(); };
  }, [delay, reduced]);

  useEffect(() => {
    if (reduced) return;
    const pulse = animate("[data-signal-pulse]", { opacity: [0.42, 0.9], scale: [0.94, 1.08], duration: 2600, ease: "inOutSine", alternate: true, loop: true });
    return () => { pulse.revert(); };
  }, [reduced]);

  const ticks = Array.from({ length: 48 }, (_, i) => {
    const major = i % 6 === 0;
    return <line key={i} x1="360" y1={major ? 42 : 45} x2="360" y2={major ? 55 : 51} stroke={major ? "#6c7a83" : "#3b4851"} strokeWidth={major ? 1.8 : 1} opacity={major ? 0.86 : 0.56} transform={`rotate(${i * 7.5} 360 228)`} />;
  });

  return (
    <div className="relative mx-auto w-full max-w-[620px]" data-signal-intro>
      <div className="mb-1 flex items-center gap-3 pl-3 md:pl-8">
        <span className="relative flex size-2"><span data-signal-pulse className="absolute inline-flex size-full rounded-full bg-[#c8f36d]" /><span className="relative inline-flex size-2 rounded-full bg-[#c8f36d]" /></span>
        <span className="font-mono text-[10px] tracking-[.19em] text-white/65">CONNECTION MODEL <span className="text-white/30">/ INTERACTIVE SCENARIO</span></span>
      </div>

      <svg
        viewBox="0 0 720 545"
        className="relative block h-auto w-full overflow-visible"
        role="img"
        aria-label="Interactive illustration of a train connection window. Adjust the first train delay to see the remaining time change."
        onPointerMove={(event) => {
          const bounds = event.currentTarget.getBoundingClientRect();
          pointer.current = { x: (event.clientX - bounds.left) / bounds.width * 720, y: (event.clientY - bounds.top) / bounds.height * 545 };
        }}
        onPointerLeave={() => { pointer.current = { x: -10000, y: -10000 }; }}
      >
        <defs>
          <radialGradient id="signal-core"><stop offset="0" stopColor="#17222a" stopOpacity=".3" /><stop offset="1" stopColor="#0d1217" stopOpacity=".04" /></radialGradient>
          <linearGradient id="track-tunnel-mask" x1={TRACK_START} y1="0" x2={TRACK_END} y2="0" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="black" />
            <stop offset="3%" stopColor="black" />
            <stop offset="9%" stopColor="white" />
            <stop offset="91%" stopColor="white" />
            <stop offset="97%" stopColor="black" />
            <stop offset="100%" stopColor="black" />
          </linearGradient>
          <mask id="track-tunnel-fade" maskUnits="userSpaceOnUse" x={TRACK_START} y="426" width={TRACK_END - TRACK_START} height="52">
            <rect x={TRACK_START} y="426" width={TRACK_END - TRACK_START} height="52" fill="url(#track-tunnel-mask)" />
          </mask>
          <clipPath id="track-window" clipPathUnits="userSpaceOnUse">
            <rect x={TRACK_START} y="426" width={TRACK_END - TRACK_START} height="52" />
          </clipPath>
        </defs>
        <circle cx="360" cy="228" r="188" fill="url(#signal-core)" />
        <circle cx="360" cy="228" r="187" fill="none" stroke="#d9e0e1" strokeOpacity=".24" strokeWidth="1" />
        <circle cx="360" cy="228" r="169" fill="none" stroke="#d9e0e1" strokeOpacity=".2" strokeWidth="10" strokeDasharray={`${RING * .75} ${RING}`} transform="rotate(-90 360 228)" />
        <circle ref={gauge} cx="360" cy="228" r="169" fill="none" stroke={tone.color} strokeWidth="10" strokeLinecap="round" strokeDasharray={`${RING * .75} ${RING}`} strokeDashoffset={0} transform="rotate(-90 360 228)" className="transition-[stroke] duration-500" />
        <g>{ticks}</g>
        <circle cx="360" cy="228" r="143" fill="none" stroke="#26343b" strokeWidth="1" strokeDasharray="2 8" />
        <circle cx="360" cy="228" r="128" fill="none" stroke="#25313a" strokeWidth="1" />
        <path d="M263 309 A127 127 0 0 1 454 133" fill="none" stroke="#c8f36d" strokeOpacity=".18" strokeWidth="1" />
        <circle data-signal-pulse cx="447" cy="139" r="3" fill="#c8f36d" />
        <text x="360" y="187" fill="#92a0a9" fontSize="11" textAnchor="middle" letterSpacing="3.2" fontFamily="ui-monospace, monospace">MINUTES LEFT TO CHANGE</text>
        <text ref={number} x="360" y="276" fill="#f5f7f2" fontSize="91" fontWeight="600" textAnchor="middle" letterSpacing="-5" fontFamily="var(--font-space-grotesk), sans-serif">90</text>
        <text x="360" y="306" fill={tone.color} fontSize="11" textAnchor="middle" letterSpacing="2.5" fontFamily="ui-monospace, monospace">{tone.label}</text>
        <text x="157" y="230" fill="#7b8992" fontSize="9" textAnchor="middle" letterSpacing="2" fontFamily="ui-monospace, monospace">ARRIVAL</text>
        <text x="563" y="230" fill="#7b8992" fontSize="9" textAnchor="middle" letterSpacing="2" fontFamily="ui-monospace, monospace">DEPARTURE</text>

        <g aria-hidden="true" opacity=".88">
          {Array.from({ length: 38 }, (_, i) => <line key={i} x1={48 + i * 17} y1="455" x2={48 + i * 17} y2="476" stroke="#625d7d" strokeWidth="1.6" opacity=".62" />)}
          <path d="M42 462 H678" stroke="#b1b5c4" strokeWidth="2.2" opacity=".8" />
          <path d="M42 468 H678" stroke="#66637e" strokeWidth="1.4" opacity=".86" />
          <path d="M42 465 H678" stroke="#292b42" strokeWidth="1" />
          <circle cx="77" cy="465" r="4.5" fill="#171522" stroke="#c8f36d" strokeWidth="1.5" />
          <circle cx="360" cy="465" r="4.5" fill="#171522" stroke="#82b9c3" strokeWidth="1.5" />
          <circle cx="643" cy="465" r="4.5" fill="#171522" stroke="#9098ae" strokeWidth="1.5" />
          <text x="77" y="505" fill="#d5d7df" fontSize="9" textAnchor="middle" letterSpacing="1.2" fontFamily="ui-monospace, monospace">NEW DELHI</text>
          <text x="360" y="505" fill="#d5d7df" fontSize="9" textAnchor="middle" letterSpacing="1.2" fontFamily="ui-monospace, monospace">CHANGE</text>
          <text x="643" y="505" fill="#d5d7df" fontSize="9" textAnchor="middle" letterSpacing="1.2" fontFamily="ui-monospace, monospace">VARANASI</text>
        </g>
        <g clipPath="url(#track-window)" mask="url(#track-tunnel-fade)">
          <ParticleTrain pointer={pointer} />
        </g>

      </svg>

      <div className="relative mx-auto max-w-[570px] px-4 pb-2 pt-0 md:px-8">
        <div className="mb-2 flex items-center justify-between gap-3">
          <label htmlFor="delay-demo" className="font-mono text-[9px] tracking-[.16em] text-white/65 md:text-[10px]">EXPLORE A DELAY</label>
          <output htmlFor="delay-demo" className="font-mono text-[10px] tabular-nums text-white/80">{delay} MIN</output>
        </div>
        <input id="delay-demo" type="range" min="0" max="105" step="5" value={delay} onChange={(e) => setDelay(Number(e.target.value))} className="signal-range h-1.5 w-full cursor-pointer appearance-none rounded-full bg-white/15 accent-[#c8f36d]" aria-describedby="signal-caption" />
        <div className="mt-2 flex items-center justify-between font-mono text-[8px] tracking-[.1em] text-white/50 md:text-[9px]">
          <span>ON TIME</span><span>RUNNING LATE</span><span>CONNECTION LOST</span>
        </div>
        <p id="signal-caption" className="mt-2 text-[10px] text-white/60">Sample delay · not a live prediction</p>
      </div>
    </div>
  );
}

export function LandingMotion() {
  const reduced = useReducedMotion();
  useEffect(() => {
    if (reduced) return;
    const timeline = createTimeline({ defaults: { duration: 850, ease: "outExpo" } });
    timeline
      .add("[data-hero-copy]", { opacity: [0, 1], translateY: [24, 0], delay: stagger(105) })
      .add("[data-signal-intro]", { opacity: [0, 1], translateY: [14, 0], scale: [0.985, 1] }, "-=540");
    return () => { timeline.revert(); };
  }, [reduced]);
  return null;
}
