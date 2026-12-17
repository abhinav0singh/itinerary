"use client";

import { useEffect, useSyncExternalStore } from "react";
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { translate, type Key, type Lang } from "./dict";
import { cn } from "@/lib/utils";

export type { Lang, Key };

const useLangStore = create<{ lang: Lang; setLang: (l: Lang) => void }>()(
  persist((set) => ({ lang: "en", setLang: (lang) => set({ lang }) }), {
    name: "fogmode-lang",
    storage: createJSONStorage(() => localStorage),
  }),
);

const noop = () => () => {};
/** false during SSR and the first client render, so markup always hydrates in English. */
function useHydrated() {
  return useSyncExternalStore(noop, () => true, () => false);
}

export function useLang(): [Lang, (l: Lang) => void] {
  const lang = useLangStore((s) => s.lang);
  const setLang = useLangStore((s) => s.setLang);
  const hydrated = useHydrated();
  const l = hydrated ? lang : "en";
  useEffect(() => {
    document.documentElement.lang = l;
  }, [l]);
  return [l, setLang];
}

export function useT() {
  const [lang] = useLang();
  return (k: Key, vars?: Record<string, string | number>) => translate(lang, k, vars);
}

/** Inline translated text, usable from server components. */
export function T({ k, vars }: { k: Key; vars?: Record<string, string | number> }) {
  const t = useT();
  return <>{t(k, vars)}</>;
}

export function LangToggle({ className, dark = false }: { className?: string; dark?: boolean }) {
  const [lang, setLang] = useLang();
  return (
    <div role="radiogroup" aria-label="Language / भाषा" className={cn("flex rounded-full border p-0.5 text-xs", dark ? "border-white/10 bg-white/[.04]" : "border-line bg-graphite", className)}>
      {(["en", "hi"] as const).map((l) => (
        <button
          key={l}
          role="radio"
          aria-checked={lang === l}
          onClick={() => setLang(l)}
          lang={l}
          className={cn("rounded-full px-2.5 py-1 font-medium transition-colors", lang === l ? dark ? "bg-[#c8f36d] text-[#101510]" : "bg-signal text-[#fbf8f0]" : dark ? "text-white/55 hover:text-white" : "text-steel hover:text-winter")}
        >
          {l === "en" ? "EN" : "हिं"}
        </button>
      ))}
    </div>
  );
}
