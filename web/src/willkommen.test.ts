import { describe, expect, it } from "vitest";

import { fresh, nextStep } from "./willkommen";

const hit = (googleId: string, title: string) => ({ googleId, title, author: "" });

describe("willkommen", () => {
  it("Sprünge 30, 60, 99, dann Schluss", () => {
    expect([nextStep(30), nextStep(60), nextStep(99)]).toEqual([60, 99, null]);
  });

  it("ohne gerade gelesene und ohne doppelte", () => {
    const out = fresh([hit("a", "Es"), hit("b", "Dark Matter"), hit("c", "Momo"), hit("c", "Momo")], [hit("x", "dark matter"), hit("a", "?")]);
    expect(out.map((h) => h.googleId)).toEqual(["c"]);
  });
});
