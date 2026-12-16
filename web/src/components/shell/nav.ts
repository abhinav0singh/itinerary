import { Route, Radar, GitCompareArrows, BellRing, History, BarChart3, Building2, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; short: string; icon: LucideIcon; description: string };

export const NAV: NavItem[] = [
  { href: "/plan", label: "Journey Planner", short: "Plan", icon: Route, description: "Enter both trains and validate" },
  { href: "/journey", label: "Journey Intelligence", short: "Journey", icon: Radar, description: "Risk, delays, weather and evidence" },
  { href: "/compare", label: "Compare Alternatives", short: "Compare", icon: GitCompareArrows, description: "Timetable-supported replacements" },
  { href: "/monitor", label: "My Journeys", short: "Monitor", icon: BellRing, description: "Email alerts and their status" },
  { href: "/replay", label: "Replay Lab", short: "Replay", icon: History, description: "Replay a real past fog night" },
  { href: "/intelligence", label: "FARE Intelligence", short: "Results", icon: BarChart3, description: "Measured results and how it works" },
  { href: "/business", label: "For Business", short: "Business", icon: Building2, description: "Concept demo and developer API" },
];
