/**
 * Smoke test: drive the frontend's own API client (zod contracts included) against a
 * running backend. Usage: NEXT_PUBLIC_API_BASE_URL=http://localhost:3001 npx tsx scripts/smoke-api.ts
 * Exits non-zero on the first contract violation or unexpected error.
 * Default journey is a real daily pair in the deployed timetable (12420 Gomti Exp NDLS→CNB,
 * then 12424 CNB→PRYJ, 80 min to change). Against tools/mock_api.py (synthetic trains) set
 * SMOKE_LEG1=90101 SMOKE_LEG2=90202 SMOKE_TO=BSB.
 */
import { api } from "@/lib/api";

const tomorrow = new Date(Date.now() + 864e5 + 5.5 * 36e5).toISOString().slice(0, 10);
const journey = {
  date: process.env.SMOKE_DATE ?? tomorrow,
  from: process.env.SMOKE_FROM ?? "NDLS",
  change: process.env.SMOKE_CHANGE ?? "CNB",
  to: process.env.SMOKE_TO ?? "PRYJ",
  leg1_train: process.env.SMOKE_LEG1 ?? "12420",
  leg2_train: process.env.SMOKE_LEG2 ?? "12424",
};

async function step<T>(name: string, fn: () => Promise<T>, show: (v: T) => string = () => "ok") {
  try {
    const v = await fn();
    console.log(`PASS ${name}: ${show(v)}`);
    return v;
  } catch (e) {
    const err = e as { code?: string; message?: string; details?: unknown };
    console.error(`FAIL ${name}: ${err.code ?? ""} ${err.message ?? e}`, JSON.stringify(err.details ?? "").slice(0, 800));
    process.exitCode = 1;
    return null;
  }
}

async function main() {
  if (api.mode !== "api") throw new Error("Set NEXT_PUBLIC_API_BASE_URL");
  await step("health", () => api.health(), (r) => r.data.status);
  await step("corridor", () => api.corridor(), (r) => `${JSON.stringify(r.data).length} bytes`);
  const risk = await step("risk", () => api.risk(journey as never), (r) => `${r.data.evidence_level}`);
  await step("explain en", () => api.explain(journey as never, "en", risk?.data), (r) => r.data.text.slice(0, 60));
  await step("explain hi", () => api.explain(journey as never, "hi", risk?.data), (r) => r.data.text.slice(0, 60));
  const idx = await step("replays", () => api.replays(), (r) => `${r.data.replays.length} replays`);
  for (const rp of idx?.data.replays ?? []) {
    for (const sc of rp.scenarios) await step(`replay ${rp.replay_id}/${sc}`, () => api.replay(rp.replay_id, sc as never), (r) => `${r.data.frames?.length ?? "?"} frames`);
  }
  const sub = await step("subscribe", () => api.subscribe(journey as never, process.env.SMOKE_EMAIL ?? "test@example.com"), (r) => r.data.sub_id);
  if (sub) {
    const { sub_id, unsubscribe_token } = sub.data;
    await step("subscription", () => api.subscription(sub_id, unsubscribe_token), (r) => r.data.state);
    await step("unsubscribe", () => api.unsubscribe(sub_id, unsubscribe_token), (r) => r.data.state);
  }
  await step("risk 422 (bad station)", async () => {
    try { await api.risk({ ...journey, from: "nd!" } as never); throw new Error("expected rejection"); }
    catch (e) { if ((e as { message?: string }).message === "expected rejection") throw e; return "rejected"; }
  }, (v) => v);
}
main();
