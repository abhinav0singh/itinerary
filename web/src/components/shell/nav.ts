import { Route, Radar, GitCompareArrows, BellRing, History, BarChart3, Building2, type LucideIcon } from "lucide-react";

import type { Key } from "@/lib/i18n/dict";

export type NavItem = { href: string; label: string; short: string; icon: LucideIcon; description: string; k: Key; kLong: Key };

export const NAV: NavItem[] = [
  { k: "nav.plan", kLong: "nav.planLong", href: "/plan", label: "Journey Planner", short: "Plan", icon: Route, description: "Enter both trains and validate" },
  { k: "nav.journey", kLong: "nav.journeyLong", href: "/journey", label: "Journey Intelligence", short: "Journey", icon: Radar, description: "Risk, delays, weather and evidence" },
  { k: "nav.compare", kLong: "nav.compareLong", href: "/compare", label: "Compare Alternatives", short: "Compare", icon: GitCompareArrows, description: "Timetable-supported replacements" },
  { k: "nav.monitor", kLong: "nav.monitorLong", href: "/monitor", label: "My Journeys", short: "Monitor", icon: BellRing, description: "Email alerts and their status" },
  { k: "nav.replay", kLong: "nav.replayLong", href: "/replay", label: "Replay Lab", short: "Replay", icon: History, description: "Replay a real past fog night" },
  { k: "nav.results", kLong: "nav.resultsLong", href: "/intelligence", label: "FARE Intelligence", short: "Results", icon: BarChart3, description: "Measured results and how it works" },
  { k: "nav.biz", kLong: "nav.businessLong", href: "/business", label: "For Business", short: "Business", icon: Building2, description: "Concept demo and developer API" },
];
