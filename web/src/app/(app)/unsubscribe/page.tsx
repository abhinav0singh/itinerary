import type { Metadata } from "next";
import { Unsubscribe } from "@/components/monitor/unsubscribe";
export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };
export default function UnsubscribePage() { return <Unsubscribe />; }
