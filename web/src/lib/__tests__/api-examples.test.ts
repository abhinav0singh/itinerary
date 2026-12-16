import { describe, it, expect } from "vitest";
import fs from "node:fs";
import * as C from "@/lib/contracts";
const ex = (f: string) => JSON.parse(fs.readFileSync(new URL("../../content/api-examples/" + f, import.meta.url), "utf8"));
const map: Record<string, { safeParse: (x: unknown) => { success: boolean; error?: { issues: unknown[] } } }> = { "corridor.json": C.Corridor, "explain.en.json": C.Explanation, "explain.hi.json": C.Explanation, "health.json": C.Health, "risk.band.json": C.RiskResponse, "risk.facts.json": C.RiskResponse, "subscribe.json": C.SubscribeResponse };
describe("backend example responses parse against the web contracts", () => { for (const [f, s] of Object.entries(map)) it(f, () => { const r = s.safeParse(ex(f)); if (!r.success) console.log(f, JSON.stringify(r.error?.issues.slice(0,5), null, 1)); expect(r.success).toBe(true); }); });
