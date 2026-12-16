import type { Metadata } from "next";
import { Planner } from "@/components/planner/planner";

export const metadata: Metadata = { title: "Journey Planner" };
export default function PlanPage() {
  return <Planner />;
}
