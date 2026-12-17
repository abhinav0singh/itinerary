"use client";

import dynamic from "next/dynamic";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

const Particles = dynamic(() => import("@/components/bits/particles"), { ssr: false });

/** Grey, translucent fog drifting slowly behind the whole page (React Bits Particles). */
export function FogParticles() {
  const reduced = useReducedMotion();
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-0 opacity-45 [filter:blur(26px)]">
      <Particles
        particleCount={60}
        particleSpread={12}
        speed={0.04}
        particleColors={["#8a97a8", "#a3adba", "#bcc4ce"]}
        alphaParticles
        particleBaseSize={4200}
        sizeRandomness={1.1}
        cameraDistance={22}
        glow={1}
        twinkle={0}
        depthOfField={1}
        moveParticlesOnHover={false}
        clickBurst={false}
        drift="forward"
        driftSpeed={0.3}
        intro={false}
        lightMode
        disableRotation
        paused={reduced}
      />
    </div>
  );
}
