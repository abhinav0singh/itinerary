"use client";
/**
 * Client state. The journey draft is kept so inputs survive navigation (R03); subscriptions keep
 * only sub_id, token and a label on this device, never the email address (R18).
 */
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import type { JourneyRequest, RiskResponse } from "@/lib/contracts";
import { setFixtureState, type FixtureState } from "@/lib/mock/api";

export type Draft = {
  from: string;
  change: string;
  to: string;
  date: string;
  leg1_train: string;
  leg2_train: string;
  leg2_date?: string;
};

export const emptyDraft = (): Draft => ({ from: "", change: "", to: "", date: "", leg1_train: "", leg2_train: "" });

type JourneyState = {
  draft: Draft;
  submitted: JourneyRequest | null;
  /** The passenger's original journey, preserved while comparing alternatives. */
  original: JourneyRequest | null;
  lastRisk: RiskResponse | null;
  setDraft: (d: Partial<Draft>) => void;
  resetDraft: () => void;
  submit: (r: JourneyRequest) => void;
  setRisk: (r: RiskResponse | null) => void;
  setOriginal: (r: JourneyRequest | null) => void;
};

export const useJourney = create<JourneyState>()(
  persist(
    (set) => ({
      draft: emptyDraft(),
      submitted: null,
      original: null,
      lastRisk: null,
      setDraft: (d) => set((s) => ({ draft: { ...s.draft, ...d } })),
      resetDraft: () => set({ draft: emptyDraft() }),
      submit: (r) => set({ submitted: r }),
      setRisk: (r) => set({ lastRisk: r }),
      setOriginal: (r) => set({ original: r }),
    }),
    { name: "fogmode.journey", storage: createJSONStorage(() => localStorage), partialize: (s) => ({ draft: s.draft, submitted: s.submitted, original: s.original }) },
  ),
);

export type SavedSub = { sub_id: string; token: string; label: string; journey: JourneyRequest; created_at: string; expires_at: string };

type SubsState = {
  subs: SavedSub[];
  add: (s: SavedSub) => void;
  remove: (id: string) => void;
};

export const useSubs = create<SubsState>()(
  persist(
    (set) => ({
      subs: [],
      add: (s) => set((st) => ({ subs: [s, ...st.subs.filter((x) => x.sub_id !== s.sub_id)] })),
      remove: (id) => set((st) => ({ subs: st.subs.filter((x) => x.sub_id !== id) })),
    }),
    { name: "fogmode.subscriptions", storage: createJSONStorage(() => localStorage) },
  ),
);

type InspectorState = { fixture: FixtureState; setFixture: (f: FixtureState) => void; open: boolean; setOpen: (o: boolean) => void };
export const useInspector = create<InspectorState>()((set) => ({
  fixture: "auto",
  setFixture: (f) => {
    setFixtureState(f);
    set({ fixture: f });
  },
  open: false,
  setOpen: (o) => set({ open: o }),
}));
