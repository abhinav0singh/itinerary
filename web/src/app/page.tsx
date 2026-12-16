import Link from "next/link";
import { ArrowRight, BarChart3, BellRing, GitCompareArrows, History, Radar } from "lucide-react";
import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { Hero } from "@/components/landing/hero";
import { CorridorReveal } from "@/components/landing/corridor-reveal";
import { cn } from "@/lib/utils";

function TopNav() {
  return (
    <header className="absolute inset-x-0 top-0 z-30">
      <nav className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 md:px-8" aria-label="Main">
        <Link href="/" className="flex items-center gap-2.5 font-display text-lg font-semibold tracking-tight">
          <Logo className="h-8 w-8" /> Fog Mode
        </Link>
        <div className="flex items-center gap-1 md:gap-2">
          <Link href="/replay" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Replay Lab</Link>
          <Link href="/intelligence" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>Results</Link>
          <Link href="/business" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden md:inline-flex")}>For Business</Link>
          <Link href="/plan" className={buttonVariants({ variant: "outline", size: "sm" })}>Open planner</Link>
        </div>
      </nav>
    </header>
  );
}

const LADDER = [
  { tag: "Probability", tone: "text-signal border-signal/40", text: "Only when the delay labels for your exact trains are exact and the model passed its checks." },
  { tag: "Risk band", tone: "text-medium border-medium/40", text: "Low, medium or high when a number would claim more than the evidence supports." },
  { tag: "Facts only", tone: "text-fog border-fog/40", text: "Live positions and timetable, with how old each one is, when there is nothing to estimate." },
];

function Pillar({ n, icon: Icon, title, lead, children, href, cta }: { n: string; icon: typeof Radar; title: string; lead: string; children: React.ReactNode; href: string; cta: string }) {
  return (
    <article className="grid gap-8 border-t border-line py-14 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-14 md:py-20">
      <div>
        <p className="font-display text-xs uppercase tracking-[0.2em] text-steel">{n}</p>
        <h2 className="mt-3 flex items-center gap-3 font-display text-3xl font-semibold tracking-tight md:text-4xl">
          <Icon className="h-7 w-7 text-signal" aria-hidden /> {title}
        </h2>
        <p className="mt-4 max-w-md text-winter/80">{lead}</p>
        <Link href={href} className={cn(buttonVariants({ variant: "link" }), "mt-4")}>
          {cta} <ArrowRight />
        </Link>
      </div>
      <div>{children}</div>
    </article>
  );
}

export default function Home() {
  return (
    <>
      <TopNav />
      <main id="main">
        <Hero />

        <div className="mx-auto max-w-6xl px-5 md:px-8">
          <Pillar n="01 · Predict" icon={Radar} title="Will the connection hold?" lead="Fog Mode reads both trains' live running, the timetable and the fog forecast along the line, and says how much it can honestly claim." href="/plan" cta="Check a connection">
            <ol className="grid gap-3">
              {LADDER.map((l, i) => (
                <li key={l.tag} className="flex gap-4 rounded-xl border border-line bg-graphite p-4">
                  <span className={cn("mt-0.5 inline-flex h-7 shrink-0 items-center rounded-full border px-3 font-display text-xs font-medium", l.tone)}>{l.tag}</span>
                  <p className="text-sm text-winter/85">
                    {l.text}
                    {i === 0 && <span className="text-steel"> Every input shows its age.</span>}
                  </p>
                </li>
              ))}
              <li className="px-1 text-xs text-steel">Cancelled or diverted trains show the fact, never a risk score.</li>
            </ol>
          </Pillar>

          <Pillar n="02 · Adapt" icon={GitCompareArrows} title="Know what to take instead." lead="If the connection looks shaky, see later trains from the same change station that the timetable supports, with the slack each one gives you." href="/compare" cta="Compare alternatives">
            <CorridorReveal />
            <p className="mt-3 text-xs text-steel">Seat availability is not checked. Book through IRCTC as usual.</p>
          </Pillar>

          <Pillar n="03 · Stay informed" icon={BellRing} title="Hear about it when it changes." lead="Subscribe with an email address. You get a confirmation first, then an alert only when new evidence changes the picture, at most three per journey." href="/monitor" cta="See My Journeys">
            <ul className="grid gap-3 text-sm sm:grid-cols-2">
              {[
                ["No repeat alarms", "An alert needs new evidence, not just another poll of the same data."],
                ["Quiet by default", "Nothing is sent until you confirm the subscription email."],
                ["One-click unsubscribe", "Every email carries its own unsubscribe link."],
                ["Your address stays private", "This app never shows or stores your email in the browser."],
              ].map(([h, t]) => (
                <li key={h} className="rounded-xl border border-line bg-graphite p-4">
                  <p className="font-medium">{h}</p>
                  <p className="mt-1 text-winter/75">{t}</p>
                </li>
              ))}
            </ul>
          </Pillar>

          <section className="grid gap-6 border-t border-line py-14 md:grid-cols-2 md:py-20" aria-label="See the evidence">
            <Link href="/replay" className="group rounded-2xl border border-line bg-graphite p-6 transition-colors hover:border-signal/50">
              <History className="h-6 w-6 text-signal" aria-hidden />
              <h2 className="mt-4 font-display text-2xl font-semibold tracking-tight">Replay a real fog night</h2>
              <p className="mt-2 text-winter/80">Step through a past night minute by minute and see what Fog Mode would have said, using only what was known at each moment.</p>
              <span className="mt-4 inline-flex items-center gap-1 text-sm text-signal">Open Replay Lab <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" /></span>
            </Link>
            <Link href="/intelligence" className="group rounded-2xl border border-line bg-graphite p-6 transition-colors hover:border-signal/50">
              <BarChart3 className="h-6 w-6 text-signal" aria-hidden />
              <h2 className="mt-4 font-display text-2xl font-semibold tracking-tight">How well does it work?</h2>
              <p className="mt-2 text-winter/80">Measured results against simple baselines, where it falls short, and how it runs on AWS: Lambda, API Gateway, DynamoDB, S3, SNS and EventBridge.</p>
              <span className="mt-4 inline-flex items-center gap-1 text-sm text-signal">Open FARE Intelligence <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" /></span>
            </Link>
          </section>
        </div>

        <footer className="border-t border-line">
          <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-8 text-xs text-steel md:flex-row md:items-center md:justify-between md:px-8">
            <p>Fog Mode estimates connection risk. It is not an official Indian Railways service. Always check announcements at the station.</p>
            <p>Built on AWS for Winter Hacks 2026.</p>
          </div>
        </footer>
      </main>
    </>
  );
}
