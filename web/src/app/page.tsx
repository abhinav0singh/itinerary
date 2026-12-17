import Link from "next/link";
import { LangToggle, T, type Key } from "@/lib/i18n";
import { ArrowRight, BellRing, GitCompareArrows, Radar, UserRoundX } from "lucide-react";
import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { ConnectionDemo } from "@/components/landing/connection-demo";
import { SearchCard } from "@/components/landing/search-card";
import { ScrollTrain } from "@/components/landing/scroll-train";
import { cn } from "@/lib/utils";
import { WaveScene } from "@/components/landing/scenes";
import { Hero3DLazy, HeroFog } from "@/components/landing/hero-lazy";
import { RevealOnScroll } from "@/components/motion/reveal";

const BENEFITS: { icon: typeof Radar; h: Key; t: Key }[] = [
  { icon: Radar, h: "ben.1h", t: "ben.1t" },
  { icon: GitCompareArrows, h: "ben.2h", t: "ben.2t" },
  { icon: BellRing, h: "ben.3h", t: "ben.3t" },
  { icon: UserRoundX, h: "ben.4h", t: "ben.4t" },
];


export default function Home() {
  return (
    <div id="landing" className="relative min-h-dvh overflow-x-clip">
      <RevealOnScroll />
      <ScrollTrain rootId="landing" />
      <div className="relative z-[1]">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-5 md:px-8">
        <Link href="/" className="flex items-center gap-2.5 font-display text-lg font-semibold tracking-tight">
          <Logo className="h-8 w-8" /> Fog Mode
        </Link>
        <nav className="flex items-center gap-1" aria-label="Main">
          <Link href="/replay" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}><T k="nav.replay" /></Link>
          <Link href="/intelligence" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}><T k="nav.results" /></Link>
          <Link href="/business" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden md:inline-flex")}><T k="nav.business" /></Link>
          <LangToggle className="mx-1" />
          <Link href="/monitor" className={buttonVariants({ variant: "outline", size: "sm" })}><T k="nav.myJourneys" /></Link>
        </nav>
      </header>

      <main id="main">
        {/* Hero: headline beside the drawn fog scene, search card across the bottom edge. */}
        <section className="relative" aria-labelledby="hero-h" data-station="New Delhi|नई दिल्ली">
          <div className="relative h-[78svh] min-h-[560px] w-full overflow-hidden md:h-[86svh] md:min-h-[640px]">
            <Hero3DLazy className="absolute inset-0" />
            {/* Paper wash so the words stay readable over the scene. */}
            <div aria-hidden className="pointer-events-none absolute inset-0 bg-gradient-to-b from-obsidian/90 via-obsidian/20 to-transparent md:bg-[linear-gradient(90deg,var(--obsidian)_0%,color-mix(in_oklab,var(--obsidian)_75%,transparent)_30%,transparent_55%)]" />
            <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-obsidian to-transparent" />
            <HeroFog />
            <div className="relative mx-auto max-w-6xl px-5 pt-6 md:px-8 md:pt-20">
              <p className="text-xs uppercase tracking-[0.22em] text-fog">
                <T k="hero.kicker" />
              </p>
              <h1 id="hero-h" className="mt-4 font-serif text-6xl leading-[0.95] tracking-tight md:text-8xl">
                <T k="hero.title1" />
                <br />
                <em className="text-signal">
                  <T k="hero.title2" />
                </em>
              </h1>
              <p className="mt-6 max-w-md text-lg text-steel">
                <T k="hero.sub" />
              </p>
            </div>
          </div>
          <div className="relative z-10 mx-auto -mt-24 max-w-6xl px-5 md:-mt-28 md:px-8">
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
                <p className="font-medium"><T k={h} /></p>
                <p className="text-sm text-steel"><T k={t} /></p>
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
                <T k="how.title1" />
                <br />
                <T k="how.title2" />
              </h2>
              <p className="mt-4 max-w-sm text-steel"><T k="how.sub" /></p>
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
            <h2 id="replay-h" className="font-serif text-4xl leading-tight md:text-5xl"><T k="replay.title" /></h2>
            <p className="mt-4 max-w-md text-steel"><T k="replay.sub" /></p>
            <Link href="/replay" className={cn(buttonVariants({ size: "lg" }), "mt-8")}>
              <T k="replay.cta" /> <ArrowRight />
            </Link>
          </div>
        </section>

        <div data-cross aria-hidden />
        <section className="border-t border-line" aria-label="Built on AWS" data-station="Patna Jn|पटना जं.">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-sm text-steel md:px-8">
            <p>
              <span className="font-medium text-winter"><T k="aws.built" /></span> · Lambda · API Gateway · DynamoDB · S3 · SNS · EventBridge · Amplify
            </p>
            <Link href="/intelligence" className="text-signal underline-offset-4 hover:underline">
              <T k="aws.how" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2 px-5 py-8 text-xs text-steel md:px-8">
          <span><T k="foot.disclaimer" /></span>
          <span><T k="foot.art" /></span>
        </div>
      </footer>
      </div>
    </div>
  );
}
