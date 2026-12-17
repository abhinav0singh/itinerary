"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Menu } from "lucide-react";
import { NAV } from "./nav";
import { Logo } from "./logo";
import { FreshnessBanner } from "./freshness-banner";
import { DataSourceBadge } from "./data-source-badge";
import { StateInspector } from "./state-inspector";
import { BrowserOnly } from "./browser-only";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { LangToggle, useT } from "@/lib/i18n";

export function AppShell({ children }: { children: React.ReactNode }) {
  const t = useT();
  const pathname = usePathname();
  const [menu, setMenu] = useState(false);
  const active = (href: string) => pathname === href || pathname.startsWith(href + "/");
  const current = NAV.find((n) => active(n.href));

  return (
    <div className="flex min-h-dvh overflow-x-clip bg-obsidian text-winter">
      {/* Desktop: compact navigation rail */}
      <nav aria-label="Primary" className="sticky top-0 hidden h-dvh w-[82px] shrink-0 flex-col items-center gap-1 border-r border-white/[.08] bg-[#0c1217] py-4 lg:flex">
        <Link href="/" className="mb-4 rounded-xl p-2 transition-colors hover:bg-white/[.06]" aria-label="Fog Mode home">
          <Logo className="size-8" />
        </Link>
        {NAV.map((n) => (
          <Link
            key={n.href}
            href={n.href}
            aria-current={active(n.href) ? "page" : undefined}
            className={cn(
              "group relative flex w-[70px] flex-col items-center gap-1 rounded-xl px-1 py-2.5 text-[10.5px] text-steel transition-colors hover:bg-white/[.045] hover:text-winter",
              active(n.href) && "bg-white/[.07] text-white",
            )}
          >
            <span className={cn("absolute left-1 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-signal transition-opacity", active(n.href) ? "opacity-100" : "opacity-0")} aria-hidden />
            <n.icon className={cn("size-5 transition-transform group-hover:scale-105", active(n.href) && "text-signal")} aria-hidden />
            <span className="leading-tight">{t(n.k)}</span>
          </Link>
        ))}
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-white/[.08] bg-[#0a0f13]/90 px-4 backdrop-blur-xl lg:px-6">
          <button className="rounded-md p-1.5 text-steel hover:text-winter lg:hidden" onClick={() => setMenu(true)} aria-label="Open navigation">
            <Menu className="size-5" />
          </button>
          <Link href="/" className="lg:hidden" aria-label="Fog Mode home">
            <Logo className="size-6" />
          </Link>
          <div className="min-w-0">
            <h1 className="truncate font-display text-[15px] font-semibold tracking-tight">{current ? t(current.kLong) : "Fog Mode"}</h1>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <LangToggle />
            <StateInspector />
            <DataSourceBadge />
          </div>
        </header>
        <FreshnessBanner />
        <main id="main" className="min-w-0 flex-1 pb-20 lg:pb-0">
          <BrowserOnly>{children}</BrowserOnly>
        </main>
      </div>

      {/* Mobile: bottom navigation with the core passenger flow */}
      <nav aria-label="Primary mobile" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-white/[.08] bg-[#0b1014]/95 backdrop-blur-xl lg:hidden">
        {NAV.filter((n) => ["/plan", "/journey", "/monitor", "/replay", "/intelligence"].includes(n.href)).map((n) => (
          <Link key={n.href} href={n.href} aria-current={active(n.href) ? "page" : undefined} className={cn("flex flex-col items-center gap-0.5 py-2 text-[10.5px] text-steel", active(n.href) && "text-winter")}>
            <n.icon className={cn("size-5", active(n.href) && "text-signal")} aria-hidden />
            {t(n.k)}
          </Link>
        ))}
      </nav>

      <Dialog open={menu} onOpenChange={setMenu}>
        <DialogContent title="Fog Mode" description="Delhi–Patna corridor, winter 2026">
          <ul className="grid gap-1">
            {NAV.map((n) => (
              <li key={n.href}>
                <Link href={n.href} onClick={() => setMenu(false)} className="flex items-center gap-3 rounded-lg p-2.5 hover:bg-graphite-2">
                  <n.icon className="size-5 text-signal" aria-hidden />
                  <span>
                    <span className="block text-sm font-medium">{t(n.kLong)}</span>
                    <span className="block text-xs text-steel">{n.description}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </DialogContent>
      </Dialog>
    </div>
  );
}
