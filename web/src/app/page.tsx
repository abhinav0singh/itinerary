import Link from "next/link";
import { LangToggle, T, type Key } from "@/lib/i18n";
import { ArrowRight, BellRing, GitCompareArrows, Radar, UserRoundX } from "lucide-react";
import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { SearchCard } from "@/components/landing/search-card";
import { HeroSignal, LandingMotion } from "@/components/landing/hero-signal";
import { cn } from "@/lib/utils";

const BENEFITS: { icon: typeof Radar; h: Key; t: Key }[] = [
  { icon: Radar, h: "ben.1h", t: "ben.1t" },
  { icon: GitCompareArrows, h: "ben.2h", t: "ben.2t" },
  { icon: BellRing, h: "ben.3h", t: "ben.3t" },
  { icon: UserRoundX, h: "ben.4h", t: "ben.4t" },
];

export default function Home() {
  return (
    <div id="landing" className="min-h-dvh overflow-x-clip bg-[#090d10] text-[#f3f5ef] selection:bg-[#c8f36d] selection:text-[#101510]">
      <LandingMotion />
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-5 py-5 md:px-10">
        <Link href="/" className="flex items-center gap-2.5 font-display text-lg font-semibold tracking-tight text-white">
          <Logo className="h-8 w-8" /> Fog Mode
        </Link>
        <nav className="flex items-center gap-1" aria-label="Main">
          <Link href="/replay" className="hidden h-9 items-center rounded-full px-3 text-sm font-medium text-white/65 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#c8f36d] sm:inline-flex"><T k="nav.replay" /></Link>
          <Link href="/intelligence" className="hidden h-9 items-center rounded-full px-3 text-sm font-medium text-white/65 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#c8f36d] sm:inline-flex"><T k="nav.results" /></Link>
          <Link href="/business" className="hidden h-9 items-center rounded-full px-3 text-sm font-medium text-white/65 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#c8f36d] md:inline-flex"><T k="nav.business" /></Link>
          <LangToggle dark className="mx-1" />
          <Link href="/monitor" className={cn(buttonVariants({ variant: "outline", size: "sm" }), "border-white/15 bg-white/[.04] text-white hover:bg-white/10")}><T k="nav.myJourneys" /></Link>
        </nav>
      </header>

      <main id="main">
        <section className="relative isolate overflow-hidden border-y border-white/[.07]" aria-labelledby="hero-h">
          <div aria-hidden className="pointer-events-none absolute inset-0 bg-cover bg-[center_55%] opacity-100 [filter:brightness(1.35)_saturate(1.1)]" style={{ backgroundImage: "url('/images/fog-mode-night-route.png')" }} />
          <div aria-hidden className="pointer-events-none absolute inset-0 bg-[linear-gradient(90deg,rgba(9,13,16,.48)_0%,rgba(9,13,16,.18)_48%,rgba(9,13,16,.20)_100%),linear-gradient(0deg,#090d10_0%,rgba(9,13,16,.12)_22%,transparent_42%,rgba(9,13,16,.18)_82%,#090d10_100%)]" />
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_16%_5%,rgba(47,85,101,.25),transparent_48%),radial-gradient(ellipse_at_88%_55%,rgba(137,172,86,.08),transparent_36%)]" />
          <div className="relative z-10 mx-auto grid max-w-7xl items-center gap-12 px-5 py-16 md:grid-cols-[1fr_1.05fr] md:gap-14 md:px-10 md:py-24">
            <div data-hero-copy>
              <p className="font-mono text-[11px] uppercase tracking-[.24em] text-[#c8f36d]"><T k="hero.kicker" /></p>
              <h1 id="hero-h" className="mt-6 max-w-2xl font-display text-5xl font-medium leading-[1.02] tracking-[-.055em] text-white md:text-7xl">
                <T k="hero.title1" /> <span className="text-[#c8f36d]"><T k="hero.title2" /></span>
              </h1>
              <p className="mt-6 max-w-lg text-base leading-7 text-[#a5afb5] md:text-lg"><T k="hero.sub" /></p>
              <div className="mt-9 flex flex-wrap items-center gap-4">
                <Link href="/plan" className="inline-flex h-12 items-center gap-3 rounded-full bg-[#c8f36d] px-6 text-sm font-semibold text-[#111710] transition-transform hover:scale-[1.02]">
                  <T k="search.go" /> <ArrowRight className="size-4" />
                </Link>
                <span className="font-mono text-[10px] tracking-[.12em] text-white/40">RAIL CONNECTION INTELLIGENCE</span>
              </div>
            </div>
            <div data-hero-copy><HeroSignal /></div>
          </div>
        </section>

        <section className="relative z-10 mx-auto -mt-2 max-w-7xl px-5 py-6 md:px-10 md:py-8" aria-label="Plan your journey">
          <SearchCard />
        </section>

        <section className="mx-auto grid max-w-7xl gap-8 px-5 py-16 sm:grid-cols-2 md:grid-cols-4 md:px-10 md:py-20" aria-label="What you get">
          {BENEFITS.map(({ icon: Icon, h, t }, index) => (
            <div key={h} className="border-t border-white/10 pt-5" data-hero-copy>
              <div className="flex items-center justify-between">
                <span className="flex size-10 items-center justify-center rounded-xl bg-white/[.06] text-[#c8f36d]"><Icon className="size-5" aria-hidden /></span>
                <span className="font-mono text-[10px] text-white/25">0{index + 1}</span>
              </div>
              <p className="mt-5 font-medium text-white"><T k={h} /></p>
              <p className="mt-1 text-sm leading-6 text-[#89959c]"><T k={t} /></p>
            </div>
          ))}
        </section>

        <section className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-5 px-5 py-10 md:px-10">
          <p className="text-sm text-[#89959c]"><span className="font-medium text-white"><T k="aws.built" /></span> · Lambda · API Gateway · DynamoDB · S3 · SNS · EventBridge · Amplify</p>
          <Link href="/intelligence" className="text-sm text-[#c8f36d] hover:underline"><T k="aws.how" /> <ArrowRight className="ml-1 inline size-4" /></Link>
        </section>
      </main>

      <footer className="border-t border-white/[.07]">
        <div className="mx-auto flex max-w-7xl flex-wrap justify-between gap-2 px-5 py-7 text-xs text-white/40 md:px-10">
          <span><T k="foot.disclaimer" /></span><span>Motion designed with Anime.js</span>
        </div>
      </footer>
    </div>
  );
}
