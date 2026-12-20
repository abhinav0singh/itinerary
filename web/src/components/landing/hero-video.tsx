"use client";

import { useEffect, useRef, useSyncExternalStore } from "react";
import { useMediaQuery, useReducedMotion } from "@/hooks/use-reduced-motion";

const noop = () => () => {};

export const HERO_POSTER = "/video/fog-hero-poster.jpg";

/**
 * Footage of Varanasi Jn in dense fog, played muted as the hero background.
 * The file has no audio track. Reduced motion or a data-saver connection
 * shows only the poster frame; the video pauses while scrolled out of view.
 */
export function HeroVideo() {
  const ref = useRef<HTMLVideoElement>(null);
  const reduced = useReducedMotion();
  const small = useMediaQuery("(max-width: 767px)");
  // No <source> in the server HTML: the browser would start fetching the desktop file on a
  // phone before hydration picks the small one. The poster shows until then.
  const mounted = useSyncExternalStore(noop, () => true, () => false);

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const saveData = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (reduced || saveData) {
      video.pause();
      return;
    }
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) video.play().catch(() => {});
      else video.pause();
    });
    io.observe(video);
    return () => io.disconnect();
  }, [reduced, small, mounted]);

  return (
    <video
      ref={ref}
      // re-mount when the source set changes so the browser picks the new file
      key={small ? "s" : "l"}
      aria-hidden
      tabIndex={-1}
      muted
      loop
      playsInline
      preload={reduced ? "none" : "metadata"}
      poster={HERO_POSTER}
      className="pointer-events-none absolute inset-0 h-full w-full object-cover object-[50%_58%] md:object-[60%_50%]"
      data-testid="hero-video"
    >
      {!mounted ? null : small ? (
        <source src="/video/fog-hero-854.mp4" type="video/mp4" />
      ) : (
        <>
          <source src="/video/fog-hero-1280.webm" type='video/webm; codecs="vp9"' />
          <source src="/video/fog-hero-1280.mp4" type="video/mp4" />
        </>
      )}
    </video>
  );
}
