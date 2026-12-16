"use client";
import { useEffect, useRef, useState } from "react";
import { CorridorMap } from "@/components/map/corridor-map";
import { useCorridor } from "@/hooks/use-corridor";
import { Skeleton } from "@/components/ui/misc";

/** The corridor map, mounted when scrolled into view so its route draw (the page's second effect) plays then. */
export function CorridorReveal() {
  const ref = useRef<HTMLDivElement>(null);
  const [inView, setInView] = useState(false);
  const { corridor } = useCorridor();
  useEffect(() => {
    if (!ref.current) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setInView(true), { threshold: 0.35 });
    io.observe(ref.current);
    return () => io.disconnect();
  }, []);
  return (
    <div ref={ref} className="relative aspect-[16/10] w-full overflow-hidden rounded-2xl border border-line bg-graphite">
      {inView && corridor ? (
        <CorridorMap
          stations={corridor.stations}
          legs={[
            { codes: ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"].filter((c) => corridor.stations.some((s) => s.code === c)), tone: "leg1" },
            { codes: ["CNB", "FTP", "PRYJ", "MZP", "BSB"].filter((c) => corridor.stations.some((s) => s.code === c)), tone: "leg2" },
          ]}
          transfer="CNB"
        />
      ) : (
        <Skeleton className="absolute inset-4" />
      )}
      <p className="absolute bottom-3 left-4 text-xs text-steel">Example route: New Delhi → change at Kanpur → Varanasi. Schematic, not to scale.</p>
    </div>
  );
}
