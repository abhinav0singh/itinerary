"use client";
import { API_MODE } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { FlaskConical, Radio, Unplug } from "lucide-react";

/** Always visible: tells the viewer whether data is live from the API or a synthetic fixture. */
export function DataSourceBadge() {
  if (API_MODE === "mock")
    return (
      <Badge tone="signal" title="Demo mode: every value on screen is a deterministic placeholder, not a prediction.">
        <FlaskConical className="size-3" aria-hidden /> Demo mode<span className="hidden sm:inline"> · synthetic data</span>
      </Badge>
    );
  if (API_MODE === "offline")
    return (
      <Badge tone="neutral" title="No API configured for this build, so no data is shown.">
        <Unplug className="size-3" aria-hidden /> Not connected
      </Badge>
    );
  return (
    <Badge tone="reliable" title="Connected to the Fog Mode API">
      <Radio className="size-3" aria-hidden /> Connected to API
    </Badge>
  );
}

export function SyntheticTag({ show = API_MODE === "mock", className }: { show?: boolean; className?: string }) {
  if (!show) return null;
  return (
    <span className={"inline-flex items-center gap-1 rounded border border-signal/40 bg-signal/10 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wider text-signal " + (className ?? "")}>
      <FlaskConical className="size-3" aria-hidden /> Synthetic
    </span>
  );
}
