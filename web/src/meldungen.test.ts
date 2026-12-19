import { describe, expect, it, vi } from "vitest";

import { ask, bindMeldungen, milestone, notify } from "./meldungen";

describe("meldungen", () => {
  it("Meilensteine nur bei 10, 25, 50, 100", () => {
    expect([9, 10, 25, 26, 50, 100].map(milestone)).toEqual([false, true, true, false, true, true]);
  });
  it("ask liefert ohne Anzeige nein", async () => {
    expect(await ask({ title: "x", ok: "ok" })).toBe(false);
  });
  it("notify und ask erreichen die Anzeige", async () => {
    const note = vi.fn();
    const q = vi.fn((x: { resolve: (y: boolean) => void }) => x.resolve(true));
    const off = bindMeldungen(note, q);
    notify("Gemerkt", "p");
    expect(note).toHaveBeenCalledWith(expect.objectContaining({ text: "Gemerkt", tone: "p" }));
    expect(await ask({ title: "x", ok: "ok" })).toBe(true);
    off();
  });
});
