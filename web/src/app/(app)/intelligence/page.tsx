import type { Metadata } from "next";
import { Results } from "@/components/intelligence/results";
import { Architecture } from "@/components/intelligence/architecture";

export const metadata: Metadata = { title: "FARE Intelligence" };

export default function IntelligencePage() {
  return (
    <div className="mx-auto flex w-full max-w-[1480px] flex-col gap-14 px-4 py-6 md:px-7 lg:gap-20 lg:px-10 lg:py-10">
      <Results />
      <div id="under-the-hood" className="border-t border-white/10 pt-10 lg:pt-14">
        <Architecture />
      </div>
    </div>
  );
}
