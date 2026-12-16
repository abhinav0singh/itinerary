import { describe, expect, it } from "vitest";
import { buildFixtureReplay, FIXTURES } from "@/lib/mock/replay-fixture";
import { checkReplay, snapshotAt, assertFrameHonest, ReplayLeakError, bounds } from "@/lib/replay/snapshot";
import { ReplayResponse, type ScenarioId } from "@/lib/contracts/replay";
import { toMs } from "@/lib/time";

const scenarios: ScenarioId[] = ["base", "slow", "patchy", "degraded"];

describe("replay fixtures", () => {
  for (const fx of FIXTURES)
    for (const s of scenarios)
      it(`${fx.replay_id}/${s} parses and never leaks the future`, () => {
        const r = ReplayResponse.parse(buildFixtureReplay(fx, s));
        expect(() => checkReplay(r)).not.toThrow();
        // outcome only on the last frame
        expect(r.frames.slice(0, -1).every((f) => f.outcome === null)).toBe(true);
        expect(r.frames[r.frames.length - 1].outcome).not.toBeNull();
      });

  it("is reproducible from its seed", () => {
    const a = buildFixtureReplay(FIXTURES[0], "patchy");
    const b = buildFixtureReplay(FIXTURES[0], "patchy");
    expect(JSON.stringify(a)).toBe(JSON.stringify(b));
  });

  it("missed and held fixtures resolve as labelled", () => {
    expect(buildFixtureReplay(FIXTURES[0], "base").frames.at(-1)!.outcome!.connection).toBe("missed");
    expect(buildFixtureReplay(FIXTURES[1], "base").frames.at(-1)!.outcome!.connection).toBe("connected");
  });

  it("snapshot never returns a frame after τ", () => {
    const r = buildFixtureReplay(FIXTURES[0], "degraded");
    const { start, end, step } = bounds(r);
    for (let tau = start - step; tau <= end + step; tau += step / 3) {
      const s = snapshotAt(r, tau);
      if (s.frame) expect(toMs(s.frame.t)).toBeLessThanOrEqual(tau);
      for (const h of s.history) expect(toMs(h.t)).toBeLessThanOrEqual(tau);
      if (!s.ended) expect(s.frame?.outcome ?? null).toBeNull();
    }
  });

  it("detects a leaking frame", () => {
    const r = buildFixtureReplay(FIXTURES[0], "base");
    const f = structuredClone(r.frames[10]);
    f.observed.push({ leg: 1, station: "CNB", event: "arrival", event_time: r.frames[r.frames.length - 1].t, delay_min: 1, reported_at: r.frames[r.frames.length - 1].t, received_at: r.frames[r.frames.length - 1].t });
    expect(() => assertFrameHonest(f, false)).toThrow(ReplayLeakError);
  });

  it("an unchanged cache over many ticks is never new evidence twice (A3)", () => {
    const r = buildFixtureReplay(FIXTURES[0], "base");
    for (let i = 1; i < r.frames.length; i++) {
      const a = r.frames[i - 1].fare, b = r.frames[i].fare;
      if (a && b && a.evidence_key === b.evidence_key) {
        expect(b.new_evidence).toBe(false);
        if (r.frames[i].alert.action !== "close") expect(r.frames[i].alert.transition).toBeNull();
      }
    }
  });
});

import fs from "node:fs";
import path from "node:path";
describe("replay engine samples (public/replays)", () => {
  const dir = path.resolve(__dirname, "../../../public/replays");
  const idx = JSON.parse(fs.readFileSync(path.join(dir, "index.json"), "utf8"));
  for (const r of idx.replays)
    for (const s of r.scenarios)
      it(`${r.replay_id}/${s} parses and is honest`, () => {
        const raw = JSON.parse(fs.readFileSync(path.join(dir, r.replay_id, `${s}.json`), "utf8"));
        const parsed = ReplayResponse.parse(raw);
        expect(() => checkReplay(parsed)).not.toThrow();
      });
});
