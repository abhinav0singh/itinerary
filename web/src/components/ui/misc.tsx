import * as React from "react";
import { cn } from "@/lib/utils";
import { AlertTriangle, Info, Loader2 } from "lucide-react";

export function Skeleton({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("animate-pulse rounded-md bg-graphite-2", className)} {...p} />;
}

export function Spinner({ className, label = "Loading" }: { className?: string; label?: string }) {
  return (
    <span role="status" className={cn("inline-flex items-center gap-2 text-steel", className)}>
      <Loader2 className="size-4 animate-spin" aria-hidden />
      <span className="text-sm">{label}</span>
    </span>
  );
}

export function Callout({ tone = "info", title, children, className, action }: { tone?: "info" | "warning" | "error"; title?: string; children?: React.ReactNode; className?: string; action?: React.ReactNode }) {
  const styles = {
    info: "border-fog/30 bg-fog/5 text-fog",
    warning: "border-signal/40 bg-signal/5 text-signal",
    error: "border-disruption/40 bg-disruption/5 text-disruption",
  }[tone];
  const Icon = tone === "info" ? Info : AlertTriangle;
  return (
    <div role={tone === "error" ? "alert" : "note"} className={cn("flex gap-3 rounded-lg border p-3 text-sm", styles, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">
        {title && <p className="font-medium text-winter">{title}</p>}
        {children && <div className="text-steel [&_strong]:text-winter">{children}</div>}
        {action && <div className="mt-2">{action}</div>}
      </div>
    </div>
  );
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return <kbd className="rounded border border-line bg-graphite-2 px-1.5 py-0.5 font-mono text-[11px] text-steel">{children}</kbd>;
}

export function SectionLabel({ children, className }: { children: React.ReactNode; className?: string }) {
  return <p className={cn("text-[11px] font-semibold uppercase tracking-[0.16em] text-steel", className)}>{children}</p>;
}

/** Secondary information, closed by default so screens stay short. */
export function More({ children, label = "Details", className }: { children: React.ReactNode; label?: string; className?: string }) {
  return (
    <details className={cn("group text-xs text-steel", className)}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded hover:text-winter [&::-webkit-details-marker]:hidden">
        <span className="transition-transform group-open:rotate-90" aria-hidden>›</span> {label}
      </summary>
      <div className="mt-2 space-y-1 leading-relaxed">{children}</div>
    </details>
  );
}
