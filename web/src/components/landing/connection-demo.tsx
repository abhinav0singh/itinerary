"use client";
/**
 * Hero illustration of the one idea behind Fog Mode: fog delays the first train, the time to change
 * shrinks, and at some point the second train is gone. Steps through a few delays on a loop;
 * with reduced motion it shows a single still state. Illustrative values, not a prediction.
 */
import { useEffect, useState } from "react";
import { useT, type Key } from "@/lib/i18n";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

const START = 2 * 60; // 02:00
const END = 9 * 60; // 09:00
const ARR = 3 * 60 + 30; // first train due 03:30
const DEP = 5 * 60; // second train leaves 05:00
const NEXT = 8 * 60; // next option 08:00
const DELAYS = [0, 35, 70, 105];

const x = (min: number) => `${((min - START) / (END - START)) * 100}%`;
const hhmm = (min: number) => `${String(Math.floor(min / 60) % 24).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;

function status(slack: number) {
  if (slack < 0) return { text: "st.missed" as Key, tone: "text-disruption", bar: "bg-disruption" };
  if (slack < 30) return { text: "st.tight" as Key, tone: "text-disruption", bar: "bg-disruption" };
  if (slack < 50) return { text: "st.risk" as Key, tone: "text-medium", bar: "bg-medium" };
  return { text: "st.holds" as Key, tone: "text-reliable", bar: "bg-reliable" };
}

export function ConnectionDemo() {
  const t = useT();
  const reduced = useReducedMotion();
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reduced) return;
    const id = setInterval(() => setI((n) => (n + 1) % DELAYS.length), 2200);
    return () => clearInterval(id);
  }, [reduced]);
  const step = reduced ? 2 : i;
  const delay = DELAYS[step];
  const arr = ARR + delay;
  const slack = DEP - arr;
  const s = status(slack);
  const showNext = slack < 30;

  return (
    <figure className="w-full" aria-label="Illustration: as the first train runs later, the time to change shrinks until the second train is missed">
      <div className="mb-6 flex items-end justify-between gap-6">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-steel">{t("demo.timeAt")}</p>
          <p className="mt-1 font-display text-5xl font-semibold tabular tracking-tight md:text-6xl">
            {slack < 0 ? `−${-slack}` : slack}
            <span className="ml-1 text-2xl text-steel md:text-3xl">{t("line.min")}</span>
          </p>
          <p className="mt-1 text-sm text-fog">{delay === 0 ? t("demo.onTime") : t("demo.late", { n: delay })}</p>
        </div>
        <p className={cn("whitespace-nowrap pb-7 font-display text-xl font-medium transition-colors duration-500 md:text-2xl", s.tone)}>{t(s.text)}</p>
      </div>

      <div className="relative">
        {/* time axis */}
        <div className="relative h-5 border-b border-line text-[11px] text-steel">
          {[2, 3, 4, 5, 6, 7, 8, 9].map((h) => (
            <span key={h} className={cn("absolute tabular", h === 2 ? "" : h === 9 ? "-translate-x-full" : "-translate-x-1/2", h % 2 ? "hidden sm:inline" : "")} style={{ left: x(h * 60) }}>
              {String(h).padStart(2, "0")}:00
            </span>
          ))}
        </div>

        <div className="relative mt-5 space-y-4">
          {/* leg 1 */}
          <div className="relative h-12">
            <span className="absolute top-0 -translate-x-full whitespace-nowrap text-xs tabular text-winter transition-[left] duration-700 ease-out" style={{ left: x(arr) }}>
              {hhmm(arr)}
            </span>
            <div className="absolute top-5 left-0 h-1.5 rounded-full bg-winter/80 transition-[width] duration-700 ease-out" style={{ width: x(arr) }} />
            {delay > 0 && (
              <div className="absolute top-5 h-1.5 rounded-r-full bg-[repeating-linear-gradient(135deg,rgba(91,111,130,.6)_0_4px,transparent_4px_8px)] transition-all duration-700 ease-out" style={{ left: x(ARR), width: `calc(${x(arr)} - ${x(ARR)})` }} />
            )}
            <span className="absolute bottom-0 left-0 text-xs text-steel">{t("demo.leg1")}</span>
          </div>

          {/* leg 2 */}
          <div className="relative h-12">
            <span className="absolute top-0 text-xs tabular text-winter" style={{ left: x(DEP) }}>{hhmm(DEP)}</span>
            <div className={cn("absolute top-5 right-0 h-1.5 rounded-full transition-colors duration-500", slack < 0 ? "bg-winter/20" : "bg-winter/80")} style={{ left: x(DEP) }} />
            <span className="absolute bottom-0 whitespace-nowrap text-xs text-steel" style={{ left: x(DEP) }}>{t("demo.leg2")}</span>
          </div>

          {/* next option */}
          <div className={cn("relative h-12 transition-opacity duration-500", showNext ? "opacity-100" : "opacity-0")} aria-hidden={!showNext}>
            <span className="absolute top-0 text-xs tabular text-signal" style={{ left: x(NEXT) }}>{hhmm(NEXT)}</span>
            <div className="absolute top-5 right-0 h-1.5 rounded-full bg-signal" style={{ left: x(NEXT) }} />
            <span className="absolute bottom-0 right-0 whitespace-nowrap text-xs text-signal">{t("demo.next")}</span>
          </div>

          {/* slack window */}
          <div
            className={cn("pointer-events-none absolute -top-2 bottom-[4.25rem] border-x border-dashed transition-all duration-700 ease-out", slack < 0 ? "border-disruption/60 bg-disruption/10" : "border-winter/25 bg-winter/[0.04]")}
            style={{ left: x(Math.min(arr, DEP)), width: `calc(${x(Math.max(arr, DEP))} - ${x(Math.min(arr, DEP))})` }}
          />
        </div>
      </div>
      <figcaption className="mt-4 text-xs text-steel">{t("demo.caption")}</figcaption>
    </figure>
  );
}
