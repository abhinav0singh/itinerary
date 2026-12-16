"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, useSyncExternalStore } from "react";
import { ArrowRight, History } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Combobox, type Option } from "@/components/planner/combobox";
import { useCorridor } from "@/hooks/use-corridor";
import { useMediaQuery, useReducedMotion } from "@/hooks/use-reduced-motion";
import { useJourney } from "@/lib/store";
import { cn } from "@/lib/utils";

const FogScene = dynamic(() => import("./fog-scene").then((m) => m.FogScene), { ssr: false });

const noop = () => () => {};
let glCache: boolean | null = null;
function webglOk() {
  if (glCache !== null) return glCache;
  try {
    const c = document.createElement("canvas");
    return (glCache = !!(c.getContext("webgl2") || c.getContext("webgl")));
  } catch {
    return (glCache = false);
  }
}

/** Static poster: the same composition in SVG. Shown first, on small screens, with reduced motion and without WebGL. */
export function HeroPoster({ animated }: { animated: boolean }) {
  const sleepers = Array.from({ length: 22 }, (_, i) => {
    const t = Math.pow(i / 22, 1.9); // perspective spacing
    const y = 900 - t * 430;
    const half = 420 * (1 - t) + 8;
    const r = (v: number) => Math.round(v * 10) / 10; // rounded so server and client markup match
    return { y: r(y), half: r(half), o: r(0.9 - t * 0.8), h: r(Math.max(2, (14 * (y - 460)) / 440)) };
  });
  return (
    <div className="absolute inset-0 overflow-hidden" aria-hidden>
      <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full -translate-y-[24%] md:translate-y-0">
        <defs>
          <radialGradient id="hp-glow" cx="0.5" cy="0.5" r="0.5">
            <stop offset="0" stopColor="#fff7ea" />
            <stop offset="0.12" stopColor="#ffd6a0" stopOpacity="0.85" />
            <stop offset="0.45" stopColor="#E8AC72" stopOpacity="0.18" />
            <stop offset="1" stopColor="#E8AC72" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="hp-sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#0b1014" />
            <stop offset="0.5" stopColor="#1a232b" />
            <stop offset="1" stopColor="#0e1418" />
          </linearGradient>
          <linearGradient id="hp-beam" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#ffd9a8" stopOpacity="0.22" />
            <stop offset="1" stopColor="#ffd9a8" stopOpacity="0" />
          </linearGradient>
        </defs>
        <rect width="1600" height="900" fill="url(#hp-sky)" />
        <path d="M800 470 L380 900 L1220 900 Z" fill="url(#hp-beam)" />
        {sleepers.map((s, i) => (
          <rect key={i} x={Math.round(800 - s.half * 1.25)} y={s.y} width={Math.round(s.half * 2.5)} height={s.h} fill="#2a3138" opacity={s.o} />
        ))}
        <path d="M800 468 L560 900 M806 468 L1040 900" stroke="#9aa4ad" strokeOpacity="0.55" strokeWidth="3" />
        {[0, 1, 2, 3].map((i) => {
          const t = [0.05, 0.3, 0.55, 0.75][i];
          const x = Math.round(800 - (1 - t) * 620 - 20), h = Math.round(520 * (1 - t) + 30);
          return <rect key={i} x={x} y={Math.round(470 - h * 0.62)} width={Math.max(2, 10 * (1 - t))} height={h} fill="#3b464f" opacity={Math.round((0.75 - t * 0.6) * 100) / 100} />;
        })}
        <circle cx="803" cy="455" r="150" fill="url(#hp-glow)" opacity="0.45" />
        <circle cx="803" cy="455" r="38" fill="url(#hp-glow)" />
      </svg>
      {/* Fog bands drift only when motion is allowed (CSS keyframes are disabled under reduced motion too). */}
      <div className={cn("absolute inset-x-[-20%] top-[38%] h-40 rounded-[50%] bg-fog/10 blur-3xl", animated && "animate-fog-drift")} />
      <div className={cn("absolute inset-x-[-30%] top-[52%] h-56 rounded-[50%] bg-fog/12 blur-3xl", animated && "animate-fog-drift-slow")} />
      <div className="absolute inset-x-0 bottom-0 h-1/2 bg-gradient-to-t from-obsidian via-obsidian/70 to-transparent" />
    </div>
  );
}

export function Hero() {
  const reduced = useReducedMotion();
  const wide = useMediaQuery("(min-width: 768px)");
  const [sceneReady, setSceneReady] = useState(false);
  const gl = useSyncExternalStore(noop, webglOk, () => false);
  const useScene = gl && wide && !reduced;

  return (
    <section className="relative isolate flex min-h-[100svh] flex-col overflow-hidden" aria-labelledby="hero-h">
      <HeroPoster animated={!reduced} />
      {useScene && (
        <div className={cn("absolute inset-0 transition-opacity duration-[1600ms]", sceneReady ? "opacity-100" : "opacity-0")}>
          <FogScene className="h-full w-full" onReady={() => setSceneReady(true)} />
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-2/3 bg-gradient-to-t from-obsidian via-obsidian/60 to-transparent" />
        </div>
      )}
      <div className="relative z-10 mx-auto flex w-full max-w-6xl flex-1 flex-col justify-end px-5 pb-10 pt-28 md:px-8 md:pb-14">
        <p className="mb-4 font-display text-xs uppercase tracking-[0.22em] text-fog">Delhi – Patna corridor · winter</p>
        <h1 id="hero-h" className="max-w-3xl font-display text-5xl font-semibold leading-[0.95] tracking-tight md:text-7xl">
          See beyond <span className="font-serif font-normal italic text-signal">the fog.</span>
        </h1>
        <p className="mt-5 max-w-xl text-base text-winter/80 md:text-lg">
          Changing trains on a fog night? Fog Mode tells you whether your connection is likely to hold, what to take instead, and emails you when that changes.
        </p>
        <QuickStart />
      </div>
    </section>
  );
}

/** Compact planner: stations and date here, trains on the planner page. Nothing is checked until then. */
function QuickStart() {
  const { corridor } = useCorridor();
  const { draft, setDraft } = useJourney();
  const router = useRouter();
  const opts = useMemo<Option[]>(
    () => (corridor?.stations ?? []).map((s) => ({ value: s.code, label: s.name, hint: s.code, keywords: s.name })),
    [corridor],
  );
  const changeOpts = useMemo(() => opts.filter((o) => corridor?.stations.find((s) => s.code === o.value)?.change_station), [opts, corridor]);
  const go = (e: React.FormEvent) => {
    e.preventDefault();
    router.push("/plan");
  };
  return (
    <form onSubmit={go} className="mt-8 rounded-2xl border border-line/80 bg-graphite/70 p-3 backdrop-blur-md md:p-4" aria-label="Start planning your connection">
      <div className="grid gap-3 md:grid-cols-[1fr_1fr_1fr_auto] md:items-end">
        <Combobox compact label="From" value={draft.from} onChange={(v) => setDraft({ from: v })} options={opts} placeholder={corridor ? "Station" : "Loading…"} />
        <Combobox compact label="Change at" value={draft.change} onChange={(v) => setDraft({ change: v })} options={changeOpts} placeholder="Change station" />
        <Combobox compact label="To" value={draft.to} onChange={(v) => setDraft({ to: v })} options={opts} placeholder="Station" />
        <Button type="submit" size="lg" className="w-full md:w-auto">
          Choose trains <ArrowRight />
        </Button>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-steel">
        <span>Your choices are kept on this device only.</span>
        <Link href="/replay" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "h-7 px-2 text-xs")}>
          <History /> Or replay a real past fog night
        </Link>
      </div>
    </form>
  );
}
