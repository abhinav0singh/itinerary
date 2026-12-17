import Link from "next/link";
import { ArrowRight, BellRing, GitCompareArrows, Radar, UserRoundX } from "lucide-react";
import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { ConnectionDemo } from "@/components/landing/connection-demo";
import { SearchCard } from "@/components/landing/search-card";
import { ScrollTrain } from "@/components/landing/scroll-train";
import { cn } from "@/lib/utils";
import { FogScene, WaveScene } from "@/components/landing/scenes";
import { FogParticles } from "@/components/landing/fog-particles";
import { RevealOnScroll } from "@/components/motion/reveal";

const BENEFITS = [
  { icon: Radar, h: "Will it hold?", t: "A clear answer for your change." },
  { icon: GitCompareArrows, h: "What instead?", t: "The next trains that still work." },
  { icon: BellRing, h: "Tell me if it changes", t: "One email, only when it matters." },
  { icon: UserRoundX, h: "No account", t: "Free. Nothing to sign up for." },
];


export default function Home() {
  return (
    <div id="landing" className="relative min-h-dvh overflow-x-clip">
      <FogParticles />
      <RevealOnScroll />
      <ScrollTrain rootId="landing" />
      <div className="relative z-[1]">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-5 md:px-8">
        <Link href="/" className="flex items-center gap-2.5 font-display text-lg font-semibold tracking-tight">
          <Logo className="h-8 w-8" /> Fog Mode
        </Link>
        <nav className="flex items-center gap-1" aria-label="Main">
          <Link href="/replay" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Replay</Link>
          <Link href="/intelligence" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Results</Link>
          <Link href="/business" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden md:inline-flex")}>For business</Link>
          <Link href="/monitor" className={buttonVariants({ variant: "outline", size: "sm" })}>My journeys</Link>
        </nav>
      </header>

      <main id="main">
        {/* Hero: headline beside the drawn fog scene, search card across the bottom edge. */}
        <section className="relative" aria-labelledby="hero-h" data-station="New Delhi|नई दिल्ली">
          <div className="mx-auto grid max-w-6xl items-end gap-8 px-5 pt-4 md:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] md:gap-12 md:px-8 md:pt-10">
            <div className="order-2 pb-10 md:order-1 md:pb-28">
              <p className="text-xs uppercase tracking-[0.22em] text-fog">Delhi – Patna · winter trains</p>
              <h1 id="hero-h" className="mt-4 font-serif text-6xl leading-[0.95] tracking-tight md:text-8xl">
                See beyond
                <br />
                <em className="text-signal">the fog.</em>
              </h1>
              <p className="mt-6 max-w-md text-lg text-steel">Changing trains on a foggy night? Know if your second train will still be there.</p>
            </div>
            <div className="relative order-1 h-72 overflow-hidden rounded-xl md:order-2 md:h-[560px]">
              <FogScene className="h-full w-full" />
            </div>
          </div>
          <div className="relative z-10 mx-auto max-w-6xl px-5 md:-mt-20 md:px-8">
            <SearchCard />
          </div>
        </section>

        {/* Benefits row, as on every railway site: icon, one bold line, one plain line. */}
        <section className="mx-auto grid max-w-6xl gap-6 px-5 py-14 sm:grid-cols-2 md:grid-cols-4 md:px-8" aria-label="What you get" data-fog data-reveal-group>
          {BENEFITS.map(({ icon: Icon, h, t }) => (
            <div key={h} data-reveal className="flex gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-signal/10 text-signal">
                <Icon className="size-5" aria-hidden />
              </span>
              <div>
                <p className="font-medium">{h}</p>
                <p className="text-sm text-steel">{t}</p>
              </div>
            </div>
          ))}
        </section>

        {/* How it works: the one idea, shown not told. */}
        <div data-cross aria-hidden />
        <section className="border-y border-line bg-graphite" aria-labelledby="how-h" data-station="Kanpur|कानपुर">
          <div data-reveal-group className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-[minmax(0,4fr)_minmax(0,8fr)] md:items-center md:px-8 md:py-24">
            <div data-reveal>
              <h2 id="how-h" className="font-serif text-4xl leading-tight md:text-5xl">
                Fog eats your
                <br />
                time to change.
              </h2>
              <p className="mt-4 max-w-sm text-steel">We watch the first train and the fog, and tell you early if the change is slipping away.</p>
            </div>
            <div data-reveal>
              <ConnectionDemo />
            </div>
          </div>
        </section>
        <div data-cross aria-hidden />

        {/* Replay: try it on a real past night. */}
        <section className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-2 md:items-center md:px-8 md:py-24" aria-labelledby="replay-h" data-station="Varanasi|वाराणसी" data-fog data-reveal-group>
          <div data-reveal className="overflow-hidden rounded-xl">
            <WaveScene className="h-auto w-full" />
          </div>
          <div data-reveal>
            <h2 id="replay-h" className="font-serif text-4xl leading-tight md:text-5xl">Relive a fog night from last winter.</h2>
            <p className="mt-4 max-w-md text-steel">Play back a real journey minute by minute and see when Fog Mode would have warned you.</p>
            <Link href="/replay" className={cn(buttonVariants({ size: "lg" }), "mt-8")}>
              Open the replay <ArrowRight />
            </Link>
          </div>
        </section>

        <div data-cross aria-hidden />
        <section className="border-t border-line" aria-label="Built on AWS" data-station="Patna Jn|पटना जं.">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-sm text-steel md:px-8">
            <p>
              <span className="font-medium text-winter">Built on AWS</span> · Lambda · API Gateway · DynamoDB · S3 · SNS · EventBridge · Amplify
            </p>
            <Link href="/intelligence" className="text-signal underline-offset-4 hover:underline">
              How well it works →
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2 px-5 py-8 text-xs text-steel md:px-8">
          <span>Not an Indian Railways service. Always check station announcements.</span>
          <span>Art inspired by Friedrich and Hokusai.</span>
        </div>
      </footer>
      </div>
    </div>
  );
}
