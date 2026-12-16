import type { Metadata } from "next";
import { Results } from "@/components/intelligence/results";
import { Architecture } from "@/components/intelligence/architecture";

export const metadata: Metadata = { title: "FARE Intelligence" };

export default function IntelligencePage() {
  return (
    <div className="mx-auto flex max-w-[1300px] flex-col gap-12 p-4 lg:p-6">
      <Results />
      <div id="under-the-hood">
        <Architecture />
      </div>
    </div>
  );
}
