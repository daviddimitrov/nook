import { describe, expect, it } from "vitest";

import { countdown, dotRange, gestureOf, nextText, SWIPE_PX, soonText, utc } from "./Empfehlungen";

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
  it("Server-Zeit ist UTC, leere Liste nennt den nächsten Termin", () => {
    expect(utc("2026-12-21T15:27:00").toISOString()).toBe("2026-12-21T15:27:00.000Z");
    expect(utc("2026-12-21T15:27:00+01:00").toISOString()).toBe("2026-12-21T14:27:00.000Z");
    const now = Date.parse("2026-12-21T12:00:00Z");
    expect(nextText(new Date("2027-01-20T15:00:00Z"), now)).toBe("Neue kommen am 20. Januar.");
    expect(nextText(new Date("2026-12-20T15:00:00Z"), now)).toBe("Neue kommen in der nächsten Nacht.");
    expect(nextText(null, now)).toBe("Neue kommen in der nächsten Nacht.");
  });
});
