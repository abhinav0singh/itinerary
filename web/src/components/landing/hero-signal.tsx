"use client";

import { animate, createTimeline, stagger } from "animejs";
import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

const RING = 2 * Math.PI * 169;
const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));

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
        aria-label="Illustration of a train connection window. Adjust the first train delay to see the remaining time change."
      >
        <defs>
          <radialGradient id="signal-core"><stop offset="0" stopColor="#17222a" stopOpacity=".3" /><stop offset="1" stopColor="#0d1217" stopOpacity=".04" /></radialGradient>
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
