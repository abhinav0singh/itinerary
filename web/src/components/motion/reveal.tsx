"use client";

import { animate, onScroll, stagger } from "animejs";
import { useEffect, useRef } from "react";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

/**
 * Children marked with [data-reveal] rise and fade in, one after another,
 * the first time the block scrolls into view. Without JS or with reduced
 * motion everything is simply visible.
 */
export function Reveal({ children, className, as: Tag = "div" }: { children: React.ReactNode; className?: string; as?: "div" | "section" }) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => {
    const el = ref.current;
    if (!el || reduced) return;
    const items = Array.from(el.querySelectorAll<HTMLElement>("[data-reveal]"));
    if (!items.length) return;
    const a = animate(items, {
      opacity: [0, 1],
      translateY: [22, 0],
      filter: ["blur(6px)", "blur(0px)"],
      duration: 900,
      delay: stagger(90),
      ease: "outExpo",
      autoplay: onScroll({ target: el, enter: "bottom-=10% top" }),
    });
    return () => {
      a.revert();
    };
  }, [reduced]);
  return (
    <Tag ref={ref} className={cn(className)}>
      {children}
    </Tag>
  );
}
