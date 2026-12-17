import type { Metadata } from "next";
import { Results } from "@/components/intelligence/results";
import { Architecture } from "@/components/intelligence/architecture";
import { LiveStatus } from "@/components/intelligence/live-status";

export const metadata: Metadata = { title: "FARE Intelligence" };

export default function IntelligencePage() {
  return (
    <div className="mx-auto flex w-full max-w-[1480px] flex-col gap-14 px-4 py-6 md:px-7 lg:gap-20 lg:px-10 lg:py-10">
      <Results />
      <div id="under-the-hood" className="flex flex-col gap-12 border-t border-white/10 pt-10 lg:pt-14">
        <LiveStatus />
        <Architecture />
      </div>
    </div>
  );
}
