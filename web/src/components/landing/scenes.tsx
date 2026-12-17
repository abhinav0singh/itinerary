"use client";

import { animate, stagger, type JSAnimation } from "animejs";
import { useEffect, useId, useRef } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

/**
 * Two hand-drawn scenes for the landing, inspired by (not copied from)
 * Friedrich's "Wanderer above the Sea of Fog" and Hokusai's "Great Wave".
 * Flat shapes in the app palette, a little paper grain, slow Anime.js motion.
 */

const INK = "#1f2630";
const PRUSSIAN = "#213a51";
const WAVE = "#436a83";
const PAPER = "#f3eee2";
const VERMILION = "#a9402b";
const CREAM = "#f6efdc";

function useLoops(ref: React.RefObject<SVGSVGElement | null>, setup: (svg: SVGSVGElement) => JSAnimation[]) {
  const reduced = useReducedMotion();
  useEffect(() => {
    const svg = ref.current;
    if (!svg || reduced) return;
    const anims = setup(svg);
    return () => anims.forEach((a) => a.revert());
  }, [ref, reduced, setup]);
}

function Grain({ id }: { id: string }) {
  return (
    <filter id={id} x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" stitchTiles="stitch" />
      <feColorMatrix values="0 0 0 0 0.12  0 0 0 0 0.13  0 0 0 0 0.16  0 0 0 0.07 0" />
    </filter>
  );
}

/** Small side-view Indian train: red engine leading to the right, blue coaches. */
export function MiniTrain({ y, coaches = 3, headlight = true }: { y: number; coaches?: number; headlight?: boolean }) {
  const cars = [];
  for (let i = 0; i < coaches; i++) {
    const x = -((i + 1) * 33);
    cars.push(
      <g key={i} transform={`translate(${x} ${y})`}>
        <rect width="31" height="12" rx="2" fill={WAVE} />
        <rect y="3" width="31" height="1.4" fill={CREAM} opacity="0.7" />
        {[4, 11, 18, 25].map((wx) => (
          <rect key={wx} x={wx} y="5.5" width="3.6" height="3" rx="0.6" fill={CREAM} />
        ))}
        {[6, 25].map((wx) => <TrainWheel key={wx} x={wx} y={12} />)}
      </g>,
    );
  }
  return (
    <g>
      {cars}
      <g transform={`translate(0 ${y})`}>
        <path d="M0 0 H28 Q35 0 35 7 V12 H0 Z" fill={VERMILION} />
        <rect y="4.5" width="35" height="1.6" fill={CREAM} />
        <rect x="24" y="1.5" width="6" height="3.5" rx="0.6" fill={CREAM} opacity="0.9" />
        <circle cx="35" cy="9" r="1.4" fill="#ffe7a3" />
        {[7, 27].map((wx) => <TrainWheel key={wx} x={wx} y={12} />)}
      </g>
      {headlight && <ellipse cx="62" cy={y + 9} rx="26" ry="7" fill="url(#beam)" />}
    </g>
  );
}

function TrainWheel({ x, y }: { x: number; y: number }) {
  return (
    <g data-train-wheel data-x={x} data-y={y} transform={`rotate(0 ${x} ${y})`}>
      <circle cx={x} cy={y} r="2.4" fill={INK} />
      <circle cx={x} cy={y} r="0.75" fill={CREAM} />
    </g>
  );
}

function fogLoops(svg: SVGSVGElement) {
    const q = (s: string) => Array.from(svg.querySelectorAll<SVGElement>(s));
    return [
      animate(q("[data-train]"), { translateX: [-140, 600], duration: 16000, ease: "linear", loop: true }),
      ...q("[data-drift]").map((el, i) =>
        animate(el, { translateX: i % 2 ? [-26, 26] : [24, -24], duration: 9000 + i * 2300, ease: "inOutSine", alternate: true, loop: true }),
      ),
      animate(q("[data-lamp]"), { opacity: [0.35, 0.9], duration: 1400, ease: "inOutSine", alternate: true, loop: true }),
    ];
}

export function FogScene({ className }: { className?: string }) {
  const LOOPS = fogLoops;
  const ref = useRef<SVGSVGElement>(null);
  const uid = useId().replace(/:/g, "");
  useLoops(ref, LOOPS);

  // Viaduct: one dark band with arched openings cut out (even-odd fill).
  let viaduct = "M-10 336 H450 V430 H-10 Z";
  for (let x = 0; x < 440; x += 48) viaduct += ` M${x + 10} 430 V374 A19 19 0 0 1 ${x + 48} 374 V430 Z`;

  return (
    <svg ref={ref} viewBox="0 0 440 560" preserveAspectRatio="xMidYMid slice" className={className} role="img" aria-label="Drawing: a traveller on a rock watches a train cross a viaduct above a sea of fog">
      <defs>
        <linearGradient id={`${uid}sky`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#cfd6dd" />
          <stop offset="0.55" stopColor="#e9e6dc" />
          <stop offset="1" stopColor={PAPER} />
        </linearGradient>
        <radialGradient id="beam">
          <stop offset="0" stopColor="#ffe7a3" stopOpacity="0.55" />
          <stop offset="1" stopColor="#ffe7a3" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${uid}lamp`}>
          <stop offset="0" stopColor="#ff8a5c" stopOpacity="0.9" />
          <stop offset="1" stopColor="#ff8a5c" stopOpacity="0" />
        </radialGradient>
        <filter id={`${uid}blur`} x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="9" />
        </filter>
        <Grain id={`${uid}grain`} />
      </defs>

      <rect width="440" height="560" fill={`url(#${uid}sky)`} />
      <circle cx="318" cy="148" r="44" fill="#f8f3e6" opacity="0.85" />

      {/* Far and middle ridges, fading into the fog like Friedrich's layers. */}
      <path d="M0 252 L38 236 L66 244 L108 214 L146 230 L188 204 L226 224 L268 196 L306 218 L348 202 L398 226 L440 210 V340 H0Z" fill="#9eabb8" opacity="0.55" />
      <g data-drift filter={`url(#${uid}blur)`} fill="#eef0ee">
        <ellipse cx="120" cy="262" rx="170" ry="20" />
        <ellipse cx="360" cy="256" rx="150" ry="16" />
      </g>
      <path d="M0 304 L52 278 L94 292 L142 262 L184 286 L224 270 L264 294 L322 266 L380 292 L440 276 V390 H0Z" fill="#71849a" opacity="0.62" />
      <g data-drift filter={`url(#${uid}blur)`} fill="#f1f1ec" opacity="0.95">
        <ellipse cx="300" cy="316" rx="190" ry="22" />
        <ellipse cx="40" cy="322" rx="140" ry="18" />
      </g>

      {/* Viaduct and the train crossing it. */}
      <path d={viaduct} fillRule="evenodd" fill="#34485c" opacity="0.88" />
      <rect x="-10" y="333" width="460" height="3.5" fill="#26364a" />
      <g data-train>
        <MiniTrain y={321} />
      </g>

      {/* The sea of fog swallowing the viaduct's feet. */}
      <g filter={`url(#${uid}blur)`}>
        <path d="M-20 384 C60 368 120 392 200 378 C280 364 340 388 460 372 V600 H-20Z" fill="#f4f2ec" />
        <g data-drift fill="#ffffff" opacity="0.7">
          <ellipse cx="110" cy="398" rx="150" ry="22" />
          <ellipse cx="380" cy="408" rx="130" ry="20" />
        </g>
        <g data-drift fill="#dfe3e6" opacity="0.8">
          <ellipse cx="250" cy="440" rx="220" ry="26" />
        </g>
      </g>

      {/* Foreground rock, the traveller and a semaphore signal. */}
      <path d="M-10 570 V472 C36 462 70 452 102 452 C132 442 160 438 186 430 L216 424 C242 430 262 442 292 454 C332 472 384 488 450 502 V570Z" fill={INK} />
      <path d="M60 470 L120 456 M240 444 L300 462 M150 470 L200 452" stroke="#3a4552" strokeWidth="1.2" fill="none" opacity="0.7" />
      <g fill={INK}>
        <circle cx="205" cy="358" r="6.5" />
        <path d="M198 366 Q205 362 212 366 L215 396 L210 398 L211 425 H206.5 L205 402 L203.5 425 H199 L200 398 L195 396 Z" />
        <path d="M197 372 L188 400 L192 401 L199 380 Z" />
        <rect x="219" y="413" width="13" height="11" rx="1.5" fill="#2c3744" />
        <rect x="223" y="410" width="5" height="3" rx="1" fill="none" stroke="#2c3744" strokeWidth="1.2" />
      </g>
      <path d="M201 368 Q208 372 214 368 L213 378 Q207 381 200 378 Z" fill={VERMILION} opacity="0.85" />
      <g>
        <rect x="341" y="392" width="3" height="88" fill={INK} />
        <rect x="343" y="398" width="28" height="5" fill={VERMILION} />
        <rect x="363" y="398" width="3" height="5" fill={CREAM} />
        <circle cx="338" cy="404" r="3" fill="#ff8a5c" />
        <circle data-lamp cx="338" cy="404" r="14" fill={`url(#${uid}lamp)`} />
      </g>

      <rect width="440" height="560" filter={`url(#${uid}grain)`} />
    </svg>
  );
}

function waveLoops(svg: SVGSVGElement) {
    const q = (s: string) => Array.from(svg.querySelectorAll<SVGElement>(s));
    const train = svg.querySelector<SVGGElement>("[data-train]");
    const state = { x: -150 };
    const rollWheels = () => {
      const degrees = (((state.x + 150) / 2.4) * 180 / Math.PI) % 360;
      q("[data-train-wheel]").forEach((wheel) => {
        wheel.setAttribute("transform", `rotate(${degrees} ${wheel.getAttribute("data-x")} ${wheel.getAttribute("data-y")})`);
      });
    };
    return [
      animate(q("[data-wave]"), { rotate: [-0.55, 0.55], translateY: [0, -1], duration: 8200, ease: "inOutSine", alternate: true, loop: true }),
      animate(q("[data-wave2]"), { translateX: [-5, 5], duration: 7000, ease: "inOutSine", alternate: true, loop: true }),
      animate(q("[data-foam]"), { scale: [0.96, 1.04], duration: 2600, delay: stagger(120), ease: "inOutSine", alternate: true, loop: true }),
      animate(state, { x: [-150, 600], duration: 14000, ease: "linear", loop: true, onUpdate: () => {
        train?.setAttribute("transform", `translate(${state.x} 0)`);
        rollWheels();
      } }),
    ];
}

export function WaveScene({ className }: { className?: string }) {
  const LOOPS = waveLoops;
  const ref = useRef<SVGSVGElement>(null);
  const uid = useId().replace(/:/g, "");
  useLoops(ref, LOOPS);

  // Claw-like foam along the lip of the curl.
  const foam: [number, number, number][] = [
    [150, 84, 8.7], [168, 74, 10.2], [188, 66, 10.2], [208, 62, 10.9], [228, 62, 10.2], [248, 66, 10.2], [266, 74, 9.4], [282, 86, 8.7], [293, 100, 8.0], [296, 114, 7.2], [290, 126, 6.5], [279, 131, 5.8],
  ];

  return (
    <svg ref={ref} viewBox="0 0 540 360" className={className} role="img" aria-label="Drawing: a great wave of fog rears over a small train">
      <defs>
        <linearGradient id={`${uid}sky`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e4d9c1" />
          <stop offset="1" stopColor={PAPER} />
        </linearGradient>
        <radialGradient id="beam">
          <stop offset="0" stopColor="#ffe7a3" stopOpacity="0.55" />
          <stop offset="1" stopColor="#ffe7a3" stopOpacity="0" />
        </radialGradient>
        <filter id={`${uid}soft`}>
          <feGaussianBlur stdDeviation="6" />
        </filter>
        <Grain id={`${uid}grain`} />
      </defs>

      <rect width="540" height="360" fill={`url(#${uid}sky)`} />
      <path d="M360 262 L418 214 L436 224 L452 206 L520 262 Z" fill="#9eabb8" opacity="0.6" />
      <path d="M440 214 L452 206 L462 214 L456 218 L448 214 Z" fill={CREAM} opacity="0.9" />


      <g data-wave2>
        <path d="M290 360 C340 312 392 296 444 302 C480 306 508 322 540 312 V360Z" fill={WAVE} />
        <path d="M330 340 C370 318 410 312 450 318" stroke={CREAM} strokeWidth="2" fill="none" opacity="0.55" />
      </g>

      <g data-wave style={{ transformOrigin: "60px 360px" }}>
        <path d="M-10 360 V236 C36 172 88 112 158 82 C210 58 272 60 302 94 C320 114 312 138 290 142 C272 145 262 130 270 117 C250 112 232 132 236 158 C240 194 282 218 334 230 C380 240 430 244 470 262 C440 300 360 330 280 360 Z" fill={PRUSSIAN} />
        <path d="M30 360 V262 C66 208 112 156 172 128 C200 116 222 116 236 130 C228 166 252 206 300 230 C340 250 392 260 430 272 C380 310 300 340 230 360 Z" fill={WAVE} />
        <g stroke={CREAM} strokeWidth="2.2" fill="none" strokeLinecap="round" opacity="0.6">
          <path d="M70 300 C100 236 140 186 196 158" />
          <path d="M110 330 C140 270 176 226 222 204" />
          <path d="M170 352 C200 300 240 266 290 250" />
        </g>
        <g fill={CREAM}>
          {foam.map(([cx, cy, r], i) => (
            <circle key={i} data-foam cx={cx} cy={cy} r={r} style={{ transformOrigin: `${cx}px ${cy}px`, transformBox: "fill-box" }} />
          ))}
        </g>
      </g>

      {/* Fog rolling off the crest. */}
      <g filter={`url(#${uid}soft)`} fill="#ffffff" opacity="0.55">
        <ellipse cx="320" cy="150" rx="70" ry="16" />
        <ellipse cx="380" cy="190" rx="90" ry="14" />
      </g>

      {/* Embankment in front of the wave, with the train running along it. */}
      <path d="M-10 336 H550 V370 H-10Z" fill="#e7dcc4" />
      <rect x="-10" y="334" width="560" height="2.6" fill={INK} />
      <g data-train>
        <MiniTrain y={322} coaches={4} />
      </g>

      <rect width="540" height="360" filter={`url(#${uid}grain)`} />
    </svg>
  );
}
