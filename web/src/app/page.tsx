import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { ConnectionDemo } from "@/components/landing/connection-demo";
import { cn } from "@/lib/utils";

const POINTS = [
  { k: "01", h: "Will it hold?", t: "One clear answer for your change." },
  { k: "02", h: "What instead?", t: "The next trains that still work." },
  { k: "03", h: "Tell me if it changes.", t: "One email, only when it matters." },
];

export default function Home() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-6 md:px-8">
        <Link href="/" className="flex items-center gap-2.5 font-display text-lg font-semibold tracking-tight">
          <Logo className="h-7 w-7" /> Fog Mode
        </Link>
        <nav className="flex items-center gap-1" aria-label="Main">
          <Link href="/replay" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Replay</Link>
          <Link href="/intelligence" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Results</Link>
          <Link href="/plan" className={buttonVariants({ variant: "outline", size: "sm" })}>Open app</Link>
        </nav>
      </header>

      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-5 md:px-8">
        <section className="grid gap-14 pb-20 pt-10 md:pt-20 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-center lg:gap-16" aria-labelledby="hero-h">
          <div>
            <h1 id="hero-h" className="font-display text-5xl font-semibold leading-[1.02] tracking-tight md:text-6xl">
              Fog makes trains late.
              <br />
              <span className="text-steel">Will you make your change?</span>
            </h1>
            <div className="mt-10 flex flex-wrap gap-3">
              <Link href="/plan" className={buttonVariants({ size: "lg" })}>
                Check my trains <ArrowRight />
              </Link>
              <Link href="/replay" className={buttonVariants({ variant: "ghost", size: "lg" })}>
                Replay a fog night
              </Link>
            </div>
          </div>
          <ConnectionDemo />
        </section>

        <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-3" aria-label="What it does">
          {POINTS.map((p) => (
            <div key={p.k} className="bg-obsidian p-6">
              <p className="text-xs tabular text-steel">{p.k}</p>
              <p className="mt-6 font-display text-xl font-medium">{p.h}</p>
              <p className="mt-1 text-sm text-steel">{p.t}</p>
            </div>
          ))}
        </section>
      </main>

      <footer className="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-2 px-5 py-10 text-xs text-steel md:px-8">
        <span>Delhi – Patna corridor. Not an Indian Railways service.</span>
        <span>Built on AWS</span>
      </footer>
    </div>
  );
}
