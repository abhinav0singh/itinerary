"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import desktop from "../../../public/art/hero-night-train.jpg";
import mobile from "../../../public/art/hero-night-train-m.jpg";

const Particles = dynamic(() => import("@/components/bits/particles"), { ssr: false });

/**
 * Night train in fog. The left side and top are washed into the sky colour so
 * the words read and the side clutter (cabinets, posts, pylons) drops away;
 * the bottom fades into the page under the search card.
 */
export function HeroImage() {
  return (
    <div aria-hidden className="absolute inset-0">
      <div className="hero-kenburns absolute inset-0">
        <Image src={desktop} alt="" priority placeholder="blur" sizes="100vw" className="hidden h-full w-full object-cover object-[60%_55%] md:block" />
        <Image src={mobile} alt="" priority placeholder="blur" sizes="100vw" className="h-full w-full object-cover object-[50%_80%] md:hidden" />
      </div>
      {/* headlight bloom, breathing slowly */}
      <div className="hero-headlight absolute left-[70%] top-[45%] hidden size-56 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle,rgba(255,232,180,0.55),rgba(255,220,150,0.15)_40%,transparent_70%)] md:block" />
      {/* masks */}
      <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(21,34,56,0.85)_0%,rgba(21,34,56,0.35)_45%,rgba(21,34,56,0.15)_100%)] md:bg-[linear-gradient(90deg,#152238_0%,rgba(21,34,56,0.92)_24%,rgba(21,34,56,0.45)_44%,rgba(21,34,56,0)_62%)]" />
      <div className="absolute inset-x-0 top-0 h-48 bg-gradient-to-b from-[#152238] to-transparent" />
      <div className="absolute inset-x-0 bottom-0 h-44 bg-gradient-to-t from-obsidian via-obsidian/60 to-transparent" />
      {/* slow drifting fog bands */}
      <div className="hero-fog-band absolute inset-x-[-20%] bottom-[22%] h-40 bg-[radial-gradient(ellipse_at_center,rgba(225,230,236,0.35),transparent_65%)] blur-2xl" />
      <div className="hero-fog-band-2 absolute inset-x-[-20%] bottom-[38%] h-32 bg-[radial-gradient(ellipse_at_center,rgba(225,230,236,0.22),transparent_65%)] blur-2xl" />
    </div>
  );
}

/** React Bits Particles as fine grey, translucent fog drifting over the hero. */
export function HeroFog() {
  const reduced = useReducedMotion();
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      <Particles
        particleCount={220}
        particleSpread={14}
        speed={0.05}
        particleColors={["#ffffff", "#e4e6e8", "#c9ced8"]}
        alphaParticles
        particleBaseSize={260}
        sizeRandomness={1.6}
        cameraDistance={18}
        glow={0.5}
        twinkle={0.15}
        depthOfField={0.5}
        moveParticlesOnHover
        hoverEffect="repel"
        particleHoverFactor={0.6}
        clickBurst={false}
        drift="forward"
        driftSpeed={0.25}
        intro={false}
        disableRotation
        opacity={0.45}
        paused={reduced}
      />
    </div>
  );
}
