import { describe, expect, it } from "vitest";
import { likelyMinutesLeft } from "../transfer";

describe("likelyMinutesLeft", () => {
  it("counts train 2's delay as time given back", () => {
    expect(likelyMinutesLeft(90, 79, 40)).toBe(51);
  });
  it("only train 1 late eats the gap", () => {
    expect(likelyMinutesLeft(90, 79, 0)).toBe(11);
  });
  it("no estimate when either train has none", () => {
    expect(likelyMinutesLeft(90, null, 10)).toBeNull();
    expect(likelyMinutesLeft(90, 10, null)).toBeNull();
  });
  it("rounds fractional delays", () => {
    expect(likelyMinutesLeft(60, 10.7, 0)).toBe(49);
  });
});
