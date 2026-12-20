import { describe, expect, it } from "vitest";
import { decided, nextOpen, padRect, toImport } from "./regal";
import type { RegalItem } from "./types";

const it1 = (o: Partial<RegalItem>): RegalItem => ({ id: "1", title: "t", author: "", have: false, ...o });
const hit = { googleId: "g", title: "t", author: "a" };

describe("regal", () => {
  it("padRect lässt 8 % Luft und bleibt im Foto", () => {
    expect(padRect({ x0: 10, y0: 10, x1: 20, y1: 30, turn: 0 }, 1000, 1000)).toEqual({ sx: 92, sy: 84, sw: 116, sh: 232 });
    expect(padRect({ x0: 0, y0: 0, x1: 100, y1: 100, turn: 0 }, 1000, 500)).toEqual({ sx: 0, sy: 0, sw: 1000, sh: 500 });
  });
  it("nextOpen überspringt Entschiedene und schon Vorhandene", () => {
    const list = [it1({ status: "nein" }), it1({ have: true }), it1({}), it1({})];
    expect(nextOpen(list)).toBe(2);
    expect(nextOpen(list, 3)).toBe(3);
    expect(nextOpen([it1({ status: "merk" })])).toBe(-1);
  });
  it("zählt Entschiedene und den Import", () => {
    const list = [it1({ status: "gelesen", hit }), it1({ status: "nein", hit }), it1({ status: "merk" }), it1({ have: true, hit }), it1({})];
    expect(decided(list)).toBe(4);
    expect(toImport(list)).toBe(1);
  });
});
