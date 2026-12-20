import { describe, expect, it } from "vitest";
import { cropBox, decided, nextOpen, toImport } from "./regal";
import type { RegalItem } from "./types";

const it1 = (o: Partial<RegalItem>): RegalItem => ({ id: "1", title: "t", author: "", have: false, ...o });
const hit = { googleId: "g", title: "t", author: "a" };

describe("regal", () => {
  it("cropBox lässt 1 % Luft und bleibt im Bild", () => {
    expect(cropBox(10, 20, 1000)).toEqual({ left: 90, width: 120 });
    expect(cropBox(0, 100, 1000)).toEqual({ left: 0, width: 1000 });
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
