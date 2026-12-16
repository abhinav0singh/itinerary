"use client";
import { useCallback, useSyncExternalStore } from "react";

/** Live media-query match. Server render and first hydration assume "no match". */
export function useMediaQuery(q: string) {
  const subscribe = useCallback(
    (cb: () => void) => {
      const mq = window.matchMedia(q);
      mq.addEventListener("change", cb);
      return () => mq.removeEventListener("change", cb);
    },
    [q],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(q).matches, () => false);
}

export function useReducedMotion() {
  return useMediaQuery("(prefers-reduced-motion: reduce)");
}
