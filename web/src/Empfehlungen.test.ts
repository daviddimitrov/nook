import { describe, expect, it } from "vitest";

import { monthOf, SWIPE_PX, swipeOf } from "./Empfehlungen";

describe("Empfehlungen", () => {
  it("wertet Wische ab 100 px", () => {
    expect(swipeOf(SWIPE_PX)).toBe("merk");
    expect(swipeOf(-SWIPE_PX)).toBe("nein");
    expect(swipeOf(SWIPE_PX - 1)).toBeNull();
    expect(swipeOf(0)).toBeNull();
  });
  it("zeigt Monat und Jahr der Neuheit", () => {
    expect(monthOf("2026-11-02")).toBe("Nov 2026");
    expect(monthOf("2026")).toBe("");
    expect(monthOf(null)).toBe("");
  });
});
