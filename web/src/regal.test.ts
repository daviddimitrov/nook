import { describe, expect, it } from "vitest";
import { decided, nextOpen, toImport } from "./regal";
import type { RegalItem } from "./types";

const it1 = (o: Partial<RegalItem>): RegalItem => ({ id: "1", title: "t", author: "", have: false, ...o });
const hit = { googleId: "g", title: "t", author: "a" };

describe("regal", () => {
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
