"use client";
import { useEffect, useRef } from "react";
import { animate } from "animejs";
import { Mail, ShieldCheck, ArrowRight } from "lucide-react";
import type { Frame } from "@/lib/contracts/replay";
import type { SubscriptionState } from "@/lib/contracts";
import { istStamp } from "@/lib/time";
import { cn } from "@/lib/utils";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

const RAIL: { id: SubscriptionState; label: string }[] = [
  { id: "watching", label: "Watching" },
  { id: "elevated", label: "Elevated" },
  { id: "alerted", label: "Alerted" },
  { id: "cleared", label: "Cleared" },
  { id: "closed", label: "Closed" },
];
const STATE_TONE: Partial<Record<SubscriptionState, string>> = {
  watching: "border-fog/50 text-fog",
  elevated: "border-medium/60 text-medium",
  alerted: "border-disruption/60 text-disruption",
  cleared: "border-reliable/60 text-reliable",
  closed: "border-steel/60 text-steel",
};

/** Alert state machine rail (V4 six states). The active state pulses once when it changes. */
export function AlertStateRail({ state }: { state: SubscriptionState }) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => {
    if (reduced || !ref.current) return;
    const el = ref.current.querySelector("[data-active=true]");
    if (!el) return;
    const a = animate(el, { scale: [1, 1.08, 1], duration: 520, ease: "outBack(2)" });
    return () => {
      a.cancel();
    };
  }, [state, reduced]);

  return (
    <section aria-label="Alert state" className="rounded-xl border border-line bg-graphite p-4">
      <h3 className="font-display text-sm font-semibold">Alert state machine</h3>
      <div ref={ref} className="mt-3 flex flex-wrap items-center gap-1.5">
        {RAIL.map((r, i) => (
          <div key={r.id} className="flex items-center gap-1.5">
            <span
              data-active={r.id === state}
              aria-current={r.id === state ? "step" : undefined}
              className={cn(
                "rounded-full border px-2.5 py-1 text-xs",
                r.id === state ? cn("bg-graphite-2 font-semibold", STATE_TONE[r.id]) : "border-line text-steel/70",
              )}
            >
              {r.label}
            </span>
            {i < RAIL.length - 1 && <ArrowRight className="size-3 text-line" aria-hidden />}
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11px] leading-relaxed text-steel">
        Alerts need two distinct observations at p ≥ 0.6 (or one new, fresh live reading at p ≥ 0.8). Re-reading the same cached data is not new evidence and moves nothing.
      </p>
    </section>
  );
}

/** Chronological log of alert actions up to τ. Emails here are simulated by the replay. */
export function AlertLog({ history }: { history: Frame[] }) {
  const events = history.filter((f) => f.alert.transition || ["alert", "all_clear", "rate_limited", "suppressed_cap"].includes(f.alert.action));
  const holds = history.filter((f) => f.alert.action === "no_new_evidence").length;
  const stale = history.filter((f) => f.alert.action === "stale_hold").length;
  return (
    <section aria-label="Alert log" className="flex-1 rounded-xl border border-line bg-graphite p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-display text-sm font-semibold">Alert log</h3>
        <p className="text-[11px] text-steel tabular">
          {holds} ticks with no new evidence · {stale} stale holds
        </p>
      </div>
      {events.length === 0 ? (
        <p className="mt-3 text-sm text-steel">No state changes yet.</p>
      ) : (
        <ol className="mt-3 max-h-56 space-y-2 overflow-auto pr-1">
          {events.map((f) => (
            <li key={f.t} className="flex gap-3 rounded-lg border border-line bg-obsidian/40 p-2.5">
              {f.alert.action === "alert" ? <Mail className="mt-0.5 size-4 shrink-0 text-disruption" aria-hidden /> : f.alert.action === "all_clear" ? <ShieldCheck className="mt-0.5 size-4 shrink-0 text-reliable" aria-hidden /> : <ArrowRight className="mt-0.5 size-4 shrink-0 text-steel" aria-hidden />}
              <div className="min-w-0 text-sm">
                <p>
                  <span className="font-medium">{f.alert.action === "alert" ? "Alert email (simulated)" : f.alert.action === "all_clear" ? "All-clear email (simulated)" : f.alert.transition ?? f.alert.action}</span>
                  <span className="text-steel"> · {istStamp(f.t)}</span>
                </p>
                {f.alert.reason && <p className="text-xs text-steel">{f.alert.reason}</p>}
                {f.alert.alert_id && <p className="font-mono text-[10.5px] text-steel">alert_id {f.alert.alert_id}</p>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
