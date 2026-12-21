import { describe, expect, it } from "vitest";

import { countdown, dotRange, gestureOf, SWIPE_PX, soonText } from "./Empfehlungen";

describe("Empfehlungen", () => {
  it("erkennt Wische und zeigt höchstens 7 Punkte", () => {
    expect(gestureOf(-SWIPE_PX)).toBe("next");
    expect(gestureOf(SWIPE_PX)).toBe("prev");
    expect(gestureOf(SWIPE_PX - 1)).toBeNull();
    expect(dotRange(0, 50)).toEqual([0, 7]);
    expect(dotRange(10, 50)).toEqual([7, 14]);
    expect(dotRange(49, 50)).toEqual([43, 50]);
    expect(dotRange(1, 3)).toEqual([0, 3]);
  });
  it("zählt bis zum Erscheinungstag", () => {
    const now = new Date(2026, 11, 21, 20, 0).getTime();
    expect(countdown("2027-01-02", now)).toEqual({ days: 11, hours: 4 });
    expect(countdown("2027-01", now)).toBeNull();
    expect(countdown("2026-12-01", now)).toBeNull();
    expect(countdown(null, now)).toBeNull();
  });
  it("nennt Tag oder Monat", () => {
    expect(soonText("2027-01-02")).toBe("erscheint am 2. Januar");
    expect(soonText("2027-03")).toBe("erscheint im März");
    expect(soonText(null)).toBe("erscheint bald");
  });
});
