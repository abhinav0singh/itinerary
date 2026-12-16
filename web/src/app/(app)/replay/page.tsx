import type { Metadata } from "next";
import { ReplayLab } from "@/components/replay/replay-lab";

export const metadata: Metadata = { title: "Replay Lab" };

export default function ReplayPage() {
  return <ReplayLab />;
}
