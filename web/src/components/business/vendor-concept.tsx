"use client";
import { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/misc";
import { mulberry32 } from "@/lib/utils";

/**
 * Concept demo for a station food vendor at Kanpur Central. Every train, delay and order here is
 * generated in the browser from a seed. Nothing comes from the API and nothing is a real customer.
 */
type Row = { train: string; name: string; sched: string; p50: number; p90: number; live: boolean; orders: number };
type Decision = "prepare" | "hold" | "review";

const NAMES = ["Simulated Express A", "Simulated Mail B", "Simulated Superfast C", "Simulated Intercity D", "Simulated Express E", "Simulated Passenger F"];

function generate(seed: number): Row[] {
  const r = mulberry32(seed);
  return NAMES.map((name, i) => {
    const p50 = Math.round(r() * 150);
    return {
      train: `SIM-${101 + i}`,
      name,
      sched: `${String((22 + i) % 24).padStart(2, "0")}:${r() < 0.5 ? "10" : "40"}`,
      p50,
      p90: p50 + 20 + Math.round(r() * 90),
      live: r() > 0.25,
      orders: 3 + Math.round(r() * 20),
    };
  });
}

/** The rule is shown on screen, so the decision is never a black box. */
function decide(x: Row): { d: Decision; why: string } {
  if (!x.live) return { d: "review", why: "No fresh live position. Check before cooking." };
  if (x.p50 > 60) return { d: "hold", why: `Likely ${x.p50} min late. Start about 30 min before the new arrival.` };
  if (x.p90 - x.p50 > 90) return { d: "review", why: "Wide range. Prepare cold items only." };
  return { d: "prepare", why: x.p50 <= 15 ? "Expected close to time. Start now." : `Likely ${x.p50} min late. Start about 30 min before the new arrival.` };
}

const TONE = { prepare: "reliable", hold: "medium", review: "fog" } as const;

export function VendorConcept() {
  const [seed, setSeed] = useState(20261218);
  const rows = useMemo(() => generate(seed), [seed]);
  const totals = rows.reduce((a, x) => ({ ...a, [decide(x).d]: (a[decide(x).d] ?? 0) + x.orders }), {} as Record<Decision, number>);
  return (
    <div className="space-y-5">
      <Callout tone="warning" title="Simulated concept, not a customer">
        Trains, delays and orders on this tab are generated in your browser to show the idea. They are not Fog Mode results and no vendor uses this today.
      </Callout>
      <div className="synthetic-watermark relative overflow-hidden rounded-2xl border border-line bg-graphite p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-display text-lg font-semibold">Platform kitchen · Kanpur Central (simulated)</p>
            <p className="text-xs text-steel">Tonight&apos;s incoming trains with pre-booked meal orders</p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => setSeed((s) => s + 1)}>
            <RefreshCw /> New simulated night
          </Button>
        </div>
        <div className="mt-4 grid grid-cols-3 gap-2 text-center">
          {(["prepare", "hold", "review"] as const).map((d) => (
            <div key={d} className="rounded-lg border border-line bg-obsidian/60 p-3">
              <p className="font-display text-2xl font-semibold tabular">{totals[d] ?? 0}</p>
              <p className="text-xs capitalize text-steel">meals to {d}</p>
            </div>
          ))}
        </div>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <caption className="sr-only">Simulated incoming trains and kitchen decisions</caption>
            <thead className="text-left text-xs text-steel">
              <tr>
                <th className="py-2 font-normal">Train</th>
                <th className="font-normal">Due</th>
                <th className="font-normal">Likely delay (range)</th>
                <th className="text-right font-normal">Orders</th>
                <th className="pl-4 font-normal">Decision</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((x) => {
                const { d, why } = decide(x);
                return (
                  <tr key={x.train} className="border-t border-line align-top">
                    <td className="py-2.5"><span className="font-mono text-xs text-steel">{x.train}</span><br />{x.name}</td>
                    <td className="py-2.5 tabular">{x.sched}</td>
                    <td className="py-2.5 tabular">{x.live ? `${x.p50} min (up to ${x.p90})` : <span className="text-steel">no live data</span>}</td>
                    <td className="py-2.5 text-right tabular">{x.orders}</td>
                    <td className="py-2.5 pl-4">
                      <Badge tone={TONE[d]} className="capitalize">{d}</Badge>
                      <p className="mt-1 max-w-[16rem] text-xs text-steel">{why}</p>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-steel">Rule: no fresh live data → review; likely delay over 60 min → hold; range wider than 90 min → review; otherwise prepare.</p>
      </div>
    </div>
  );
}
