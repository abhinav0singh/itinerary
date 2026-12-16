import type { Metadata } from "next";
import { Compare } from "@/components/compare/compare";
export const metadata: Metadata = { title: "Compare Alternatives" };
export default function ComparePage() { return <Compare />; }
