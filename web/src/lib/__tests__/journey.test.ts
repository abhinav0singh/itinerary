import { describe, expect, it } from "vitest";
import { validateJourney } from "@/lib/journey";
import { stationByCode, trainByNumber } from "@/lib/mock/reference";

const L = { train: trainByNumber, station: stationByCode };
const today = "2026-12-17";

describe("validateJourney", () => {
  it("accepts an overnight connection across midnight", () => {
    const r = validateJourney({ date: "2026-12-18", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12560", leg2_train: "04403" }, L, today);
    expect(r.ok).toBe(true);
    expect(r.slackMin).toBe(90);
    expect(r.labelQuality).toBe("exact");
    expect(r.leg2!.startDate).toBe("2026-12-19");
  });
  it("keeps leading zeros", () => {
    const r = validateJourney({ date: "2026-12-18", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12560", leg2_train: "04403" }, L, today);
    expect(r.leg2!.train.number).toBe("04403");
  });
  it("rejects wrong direction", () => {
    const r = validateJourney({ date: "2026-12-18", from: "CNB", change: "NDLS", to: "BSB", leg1_train: "12560", leg2_train: "04403" }, L, today);
    expect(r.ok).toBe(false);
    expect(r.issues.some((i) => i.code === "wrong_direction")).toBe(true);
  });
  it("rejects non-running days", () => {
    // 12394 runs Mon, Wed, Fri, Sat; 2026-12-22 is a Tuesday
    const r = validateJourney({ date: "2026-12-22", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12394", leg2_train: "04403" }, L, today);
    expect(r.issues.some((i) => i.code === "not_running")).toBe(true);
  });
  it("flags approximate labels when leg 2 passes through", () => {
    const r = validateJourney({ date: "2026-12-18", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12004", leg2_train: "12560", leg2_date: "2026-12-19" }, L, today);
    expect(r.labelQuality).toBe("approximate");
  });
  it("rejects dates beyond 7 days", () => {
    const r = validateJourney({ date: "2026-12-30", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "12560", leg2_train: "04403" }, L, today);
    expect(r.issues.some((i) => i.code === "too_far_ahead")).toBe(true);
  });
  it("warns on unverified timetable", () => {
    const r = validateJourney({ date: "2026-12-21", from: "NDLS", change: "CNB", to: "BSB", leg1_train: "04019", leg2_train: "14119" }, L, today);
    expect(r.issues.some((i) => i.code === "timetable_unverified")).toBe(true);
  });
});
