"use client";

import dynamic from "next/dynamic";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

/** three.js scene, loaded only in the browser. */
export const Hero3DLazy = dynamic(() => import("./hero-3d").then((m) => m.Hero3D), {
  ssr: false,
  loading: () => <div className="absolute inset-0 bg-[#e9e5da]" />,
});

const Particles = dynamic(() => import("@/components/bits/particles"), { ssr: false });

/** React Bits Particles as fine grey, translucent fog drifting over the hero. */
export function HeroFog() {
  const reduced = useReducedMotion();
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      <Particles
        particleCount={260}
        particleSpread={14}
        speed={0.05}
        particleColors={["#ffffff", "#e4e6e8", "#c9ced8"]}
        alphaParticles
        particleBaseSize={340}
        sizeRandomness={1.6}
        cameraDistance={18}
        glow={0.4}
        twinkle={0.1}
        depthOfField={0.5}
        moveParticlesOnHover
        hoverEffect="repel"
        particleHoverFactor={0.6}
        clickBurst={false}
        drift="forward"
        driftSpeed={0.25}
        intro={false}
        lightMode
        disableRotation
        opacity={0.4}
        paused={reduced}
      />
    </div>
  );
}
