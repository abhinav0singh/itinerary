"use client";
import { SlidersHorizontal } from "lucide-react";
import { API_MODE } from "@/lib/api";
import { FIXTURE_STATES } from "@/lib/mock/api";
import { useInspector } from "@/lib/store";
import { Dialog, DialogContent } from "@/components/ui/dialog";

const LABELS: Record<string, string> = {
  auto: "Auto (from journey)",
  probability: "Probability level",
  band: "Band level",
  facts: "Facts only",
  live_stale: "Live data stale",
  live_missing: "Live data missing",
  forecast_aging: "Forecast aging",
  weather_unavailable: "Weather unavailable",
  cancelled: "Train cancelled",
  diverted: "Train diverted",
  status_unknown: "Status unknown",
  no_alternatives: "No alternatives",
  model_unavailable: "Model unavailable (503)",
  network_error: "Network error",
};

/** Mock mode only: force fixture states so every screen state can be reviewed (spec §10 checklist). */
export function StateInspector() {
  const { fixture, setFixture, open, setOpen } = useInspector();
  if (API_MODE !== "mock") return null;
  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="flex items-center gap-1.5 rounded-full border border-line bg-graphite px-2.5 py-1 text-xs text-steel hover:text-winter"
      >
        <SlidersHorizontal className="size-4" aria-hidden />
        <span className="hidden sm:inline">State inspector</span>{fixture !== "auto" && <span className="text-signal">· {LABELS[fixture]}</span>}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="State inspector" description="Mock mode only. Forces the fixture API into a given state so each screen state can be reviewed. Re-run the journey check after changing it.">
          <div className="grid grid-cols-2 gap-2">
            {FIXTURE_STATES.map((s) => (
              <button
                key={s}
                onClick={() => setFixture(s)}
                aria-pressed={fixture === s}
                className={"rounded-lg border px-3 py-2 text-left text-sm " + (fixture === s ? "border-signal bg-signal/10 text-winter" : "border-line text-steel hover:text-winter")}
              >
                {LABELS[s]}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
