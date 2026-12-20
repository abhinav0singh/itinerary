import { afterEach, describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import { Health } from "@/lib/contracts";
import { railradarMessage } from "@/lib/feeds";

const base = Health.parse(JSON.parse(fs.readFileSync(new URL("../../content/api-examples/health.json", import.meta.url), "utf8")));
const rr = (over: Partial<typeof base.feeds.railradar>) => ({ ...base.feeds.railradar, ...over });

describe("live running-status banner copy", () => {
  it("says nothing when the feed is ok", () => {
    expect(railradarMessage(rr({ status: "ok" }))).toBeNull();
  });
  it("never invents an age when no reading ever arrived", () => {
    const m = railradarMessage(rr({ status: "unavailable", last_success_at: null, age_min: null }))!;
    expect(m).toContain("no live reading received yet");
    expect(m).not.toContain("unknown age");
  });
  it("names an exhausted daily quota", () => {
    const q = { ...base.feeds.railradar.quota, used_ondemand: 9, limit_ondemand: 9, used_scheduled: 32, limit_scheduled: 32 };
    expect(railradarMessage(rr({ status: "unavailable", last_success_at: null, age_min: null, quota: q }))).toContain("quota is used up");
  });
  it("says why the feed is down, without exposing anything secret", () => {
    const m = railradarMessage(rr({ status: "unavailable", last_success_at: null, age_min: null, last_failure_reason: "401 UNAUTHORIZED" }))!;
    expect(m).toContain("RailRadar rejected the API key");
    expect(railradarMessage(rr({ status: "unavailable", last_success_at: null, age_min: null, last_failure_reason: "0 NETWORK" }))).toContain("could not be reached");
  });
  it("distinguishes a full on-demand allowance from the scheduled allowance", () => {
    const q = { ...base.feeds.railradar.quota, used_ondemand: 9, limit_ondemand: 9, used_scheduled: 12, limit_scheduled: 32 };
    const m = railradarMessage(rr({ status: "unavailable", quota: q }))!;
    expect(m).toContain("on-demand lookup limit is reached");
    expect(m).not.toContain("quota is used up");
  });
  it("dates the previous rejection and keeps the unavailable state in Hindi", () => {
    const feed = rr({ status: "unavailable", last_success_at: null, last_failure_reason: "401 UNAUTHORIZED", last_failure_at: "2026-12-20T05:50:28+05:30" });
    expect(railradarMessage(feed)).toContain("last attempt [05:50 IST");
    expect(railradarMessage(feed, "hi")).toContain("लाइव ट्रेन की जानकारी उपलब्ध नहीं है");
    expect(railradarMessage(feed, "hi")).toContain("पिछली जाँच");
    expect(railradarMessage({ ...feed, status: "ok" }, "hi")).toBeNull();
  });
  it("reports a stale reading with its real age", () => {
    expect(railradarMessage(rr({ status: "stale", last_success_at: "2026-12-19T10:00:00+05:30", age_min: 95 }))).toContain("1 h 35 min");
  });
});

describe("demo data is opt-in, never a silent fallback", () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); });

  it("a production build with no API URL shows nothing rather than fixtures", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "");
    vi.stubEnv("NEXT_PUBLIC_DEMO_MODE", "");
    const { api, API_MODE } = await import("@/lib/api");
    expect(API_MODE).toBe("offline");
    await expect(api.health()).rejects.toMatchObject({ code: "not_configured" });
    await expect(api.corridor()).rejects.toMatchObject({ code: "not_configured" });
  });

  it("demo mode must be switched on explicitly in production", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "");
    vi.stubEnv("NEXT_PUBLIC_DEMO_MODE", "on");
    const { API_MODE } = await import("@/lib/api");
    expect(API_MODE).toBe("mock");
  });

  it("an API failure is reported, not replaced with fixtures", async () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "https://api.invalid");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    const { api, API_MODE } = await import("@/lib/api");
    expect(API_MODE).toBe("api");
    await expect(api.health()).rejects.toMatchObject({ code: "network" });
    vi.unstubAllGlobals();
  });
});
