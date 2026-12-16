"use client";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { ArrowRight, ArrowLeftRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Combobox, type Option } from "@/components/planner/combobox";
import { useCorridor } from "@/hooks/use-corridor";
import { MAX_DAYS_AHEAD } from "@/lib/journey";
import { useJourney } from "@/lib/store";
import { istDateKey } from "@/lib/time";

const addDays = (d: string, n: number) => new Date(Date.parse(d) + n * 86_400_000).toISOString().slice(0, 10);

/**
 * The hero search card, in the shape every railway site uses: From ⇄ To, a date, one button.
 * Ours adds the change station. Trains are picked on the planner, which this fills in.
 */
export function SearchCard() {
  const { corridor } = useCorridor();
  const { draft, setDraft } = useJourney();
  const router = useRouter();
  const [today] = useState(() => istDateKey(Date.now()));
  const opts = useMemo<Option[]>(() => (corridor?.stations ?? []).map((s) => ({ value: s.code, label: s.name, hint: s.code, keywords: s.name })), [corridor]);
  const changeOpts = useMemo(() => opts.filter((o) => corridor?.stations.find((s) => s.code === o.value)?.change_station), [opts, corridor]);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        router.push("/plan");
      }}
      className="rounded-2xl border border-line bg-graphite p-3 shadow-[0_24px_60px_-28px_rgba(26,28,34,0.35)] md:p-4"
      aria-label="Check a connection"
    >
      <div className="grid gap-2 md:grid-cols-[1fr_auto_1fr_1fr_11rem_auto] md:items-end md:gap-3">
        <Field label="From">
          <Combobox compact label="From" value={draft.from} onChange={(v) => setDraft({ from: v })} options={opts} placeholder={corridor ? "New Delhi" : "Loading…"} />
        </Field>
        <button
          type="button"
          onClick={() => setDraft({ from: draft.to, to: draft.from })}
          className="hidden size-9 items-center justify-center self-end rounded-full border border-line bg-obsidian text-steel hover:text-winter md:mb-1 md:flex"
          aria-label="Swap from and to"
        >
          <ArrowLeftRight className="size-4" />
        </button>
        <Field label="Change at">
          <Combobox compact label="Change at" value={draft.change} onChange={(v) => setDraft({ change: v })} options={changeOpts} placeholder="Kanpur" />
        </Field>
        <Field label="To">
          <Combobox compact label="To" value={draft.to} onChange={(v) => setDraft({ to: v })} options={opts} placeholder="Varanasi" />
        </Field>
        <Field label="Date">
          <input
            type="date"
            aria-label="Date"
            min={today}
            max={addDays(today, MAX_DAYS_AHEAD)}
            value={draft.date}
            onChange={(e) => setDraft({ date: e.target.value })}
            className="h-11 w-full rounded-lg border border-line bg-obsidian/60 px-3 text-sm text-winter [color-scheme:light] focus:border-signal focus:outline-none"
          />
        </Field>
        <Button type="submit" size="lg" className="mt-1 w-full md:mt-0 md:w-auto">
          Check my connection <ArrowRight />
        </Button>
      </div>
    </form>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 px-1 text-[11px] font-medium uppercase tracking-[0.14em] text-steel" aria-hidden>
        {label}
      </p>
      {children}
    </div>
  );
}
