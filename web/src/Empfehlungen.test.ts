import { describe, expect, it } from "vitest";

import { countdown, gestureOf, SWIPE_PX, soonText } from "./Empfehlungen";

describe("Empfehlungen", () => {
  it("erkennt Wische", () => {
    expect(gestureOf(-SWIPE_PX, 0)).toBe("next");
    expect(gestureOf(SWIPE_PX, 10)).toBe("prev");
    expect(gestureOf(10, -SWIPE_PX)).toBe("up");
    expect(gestureOf(0, SWIPE_PX)).toBe("down");
    expect(gestureOf(SWIPE_PX - 1, 0)).toBeNull();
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
