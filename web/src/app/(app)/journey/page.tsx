import type { Metadata } from "next";
import { JourneyWorkspace } from "@/components/journey/journey-workspace";

export const metadata: Metadata = { title: "Journey Intelligence" };
export default function JourneyPage() {
  return <JourneyWorkspace />;
}
