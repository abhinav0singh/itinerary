import { cn } from "@/lib/utils";
import { signedMin } from "@/lib/time";

/**
 * P10–P90 delay range with the median (E11). Only supported ranges are drawn; when the API gives
 * no range, the bar says so instead of inventing one. `budget` = scheduled slack minus the minimum
 * connection time: a leg-1 delay beyond it means the connection is missed.
 */
export function DelayRange({ label, p10, p50, p90, budget, className }: { label: string; p10: number | null; p50: number | null; p90: number | null; budget?: number; className?: string }) {
  if (p10 === null || p50 === null || p90 === null)
    return (
      <div className={className}>
        <p className="text-xs text-steel">{label}</p>
        <p className="mt-1 text-sm text-steel">No supported delay range at this evidence level.</p>
      </div>
    );
  const lo = Math.min(-15, p10 - 10);
  const hi = Math.max(budget !== undefined ? budget + 30 : 60, p90 + 15);
  const x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  const over = budget !== undefined && p50 > budget;
  return (
    <div className={className}>
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-xs text-steel">{label}</p>
        <p className={cn("text-sm font-medium tabular", over ? "text-disruption" : "text-winter")}>{signedMin(p50)}</p>
      </div>
      <div className="relative mt-2 h-6" aria-label={`${label}: likely ${signedMin(p10)} to ${signedMin(p90)}, median ${signedMin(p50)}`} role="img">
        <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
        {budget !== undefined && (
          <>
            <div className="absolute inset-y-0 right-0 bg-disruption/10" style={{ left: x(budget) }} />
            <div className="absolute inset-y-0 w-px bg-disruption/70" style={{ left: x(budget) }} />
          </>
        )}
        <div className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-signal/35" style={{ left: x(p10), width: `calc(${x(p90)} - ${x(p10)})` }} />
        <div className="absolute top-1/2 h-4 w-0.5 -translate-y-1/2 rounded bg-signal" style={{ left: x(p50) }} />
        <div className="absolute top-1/2 h-3 w-px -translate-y-1/2 bg-steel" style={{ left: x(0) }} />
      </div>
      <div className="mt-0.5 flex justify-between text-[10.5px] text-steel tabular">
        <span>P10 {signedMin(p10)}</span>
        {budget !== undefined && <span className="text-disruption/90">miss beyond {signedMin(budget)}</span>}
        <span>P90 {signedMin(p90)}</span>
      </div>
    </div>
  );
}
