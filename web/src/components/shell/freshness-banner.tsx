"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Health } from "@/lib/contracts";
import { humanAge } from "@/lib/time";
import { AlertTriangle, CloudFog, ServerCrash } from "lucide-react";

/** Global freshness banner driven by GET /v1/health (R14, V4 failure table). */
export function FreshnessBanner() {
  const [h, setH] = useState<Health | null>(null);
  const [down, setDown] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .health()
        .then((r) => alive && (setH(r.data), setDown(false)))
        .catch(() => alive && setDown(true));
    load();
    const id = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const msgs: { icon: React.ReactNode; text: string }[] = [];
  if (down) msgs.push({ icon: <ServerCrash className="size-4" />, text: "Can't reach the service health check. Results may be unavailable." });
  if (h) {
    if (!h.model_loaded) msgs.push({ icon: <ServerCrash className="size-4" />, text: "Prediction model not loaded. Only timetable facts are available." });
    const rr = h.feeds.railradar;
    if (rr.status === "stale" || rr.status === "unavailable")
      msgs.push({ icon: <AlertTriangle className="size-4" />, text: `Live data unavailable, last reading ${humanAge(rr.age_min)} ago. Same-day results fall back to the day-ahead model; no escalating alerts.` });
    const fc = h.feeds.forecast;
    if (fc.freshness === "aging") msgs.push({ icon: <CloudFog className="size-4" />, text: `Forecast aging (${humanAge(fc.age_min)} since ${fc.age_basis === "since_issued" ? "issued" : "fetched"}).` });
    if (fc.freshness === "stale" || fc.status === "unavailable") msgs.push({ icon: <CloudFog className="size-4" />, text: "Weather forecast unavailable; the no-weather model is serving and fog risk is hidden." });
  }
  if (!msgs.length) return null;
  return (
    <div role="status" className="border-b border-signal/30 bg-signal/[0.06] px-4 py-2 text-sm text-signal lg:px-6">
      {msgs.map((m, i) => (
        <p key={i} className="flex items-center gap-2">
          {m.icon}
          <span className="text-winter/90">{m.text}</span>
        </p>
      ))}
    </div>
  );
}
