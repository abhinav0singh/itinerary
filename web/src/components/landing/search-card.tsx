"use client";
import { useRouter } from "next/navigation";
import { useT } from "@/lib/i18n";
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

  const t = useT();
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        router.push("/plan");
      }}
      className="rounded-[1.5rem] border border-white/10 bg-[#11171d] p-3 shadow-[0_28px_70px_-32px_rgba(0,0,0,.85)] md:p-4"
      aria-label={t("search.aria")}
    >
      <div className="grid gap-2 md:grid-cols-[1fr_auto_1fr_1fr_11rem_auto] md:items-end md:gap-3">
        <Field label={t("search.from")}>
          <Combobox appearance="dark" compact label={t("search.from")} value={draft.from} onChange={(v) => setDraft({ from: v })} options={opts} placeholder={corridor ? "New Delhi" : "Loading…"} />
        </Field>
        <button
          type="button"
          onClick={() => setDraft({ from: draft.to, to: draft.from })}
          className="hidden size-9 items-center justify-center self-end rounded-full border border-white/12 bg-white/[.04] text-white/60 hover:bg-white/10 hover:text-white md:mb-1 md:flex"
          aria-label={t("search.swap")}
        >
          <ArrowLeftRight className="size-4" />
        </button>
        <Field label={t("search.change")}>
          <Combobox appearance="dark" compact label={t("search.change")} value={draft.change} onChange={(v) => setDraft({ change: v })} options={changeOpts} placeholder="Kanpur" />
        </Field>
        <Field label={t("search.to")}>
          <Combobox appearance="dark" compact label={t("search.to")} value={draft.to} onChange={(v) => setDraft({ to: v })} options={opts} placeholder="Varanasi" />
        </Field>
        <Field label={t("search.date")}>
          <input
            type="date"
            aria-label={t("search.date")}
            min={today}
            max={addDays(today, MAX_DAYS_AHEAD)}
            value={draft.date}
            onChange={(e) => setDraft({ date: e.target.value })}
            className="h-11 w-full rounded-xl border border-white/12 bg-white/[.035] px-3 text-sm text-white [color-scheme:dark] focus:border-[#c8f36d] focus:outline-none"
          />
        </Field>
        <Button type="submit" size="lg" className="mt-1 w-full !bg-[#c8f36d] !text-[#0a0f12] hover:!bg-[#d8ff84] md:mt-0 md:w-auto">
          {t("search.go")} <ArrowRight />
        </Button>
      </div>
    </form>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 px-1 text-[11px] font-medium uppercase tracking-[0.14em] text-white/55" aria-hidden>
        {label}
      </p>
      {children}
    </div>
  );
}
