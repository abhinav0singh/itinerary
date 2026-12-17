"use client";

import { animate, onScroll, stagger, type JSAnimation } from "animejs";
import { useEffect } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

/**
 * Mount once per page. Every [data-reveal-group] fades its [data-reveal]
 * children up, one after another, the first time it scrolls into view.
 * With reduced motion (or before JS) everything is simply visible.
 */
export function RevealOnScroll() {
  const reduced = useReducedMotion();
  useEffect(() => {
    if (reduced) return;
    const anims: JSAnimation[] = [];
    document.querySelectorAll<HTMLElement>("[data-reveal-group]").forEach((group) => {
      const items = Array.from(group.querySelectorAll<HTMLElement>("[data-reveal]"));
      if (!items.length) return;
      anims.push(
        animate(items, {
          opacity: [0, 1],
          translateY: [24, 0],
          filter: ["blur(6px)", "blur(0px)"],
          duration: 900,
          delay: stagger(110),
          ease: "outExpo",
          autoplay: onScroll({ target: group, enter: "bottom-=8% top", repeat: false }),
        }),
      );
    });
    return () => anims.forEach((a) => a.revert());
  }, [reduced]);
  return null;
}
