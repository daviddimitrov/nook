import { describe, expect, it } from "vitest";

import { lesetyp, lesetypBild } from "./lesetypen";
import type { Book } from "./types";

let id = 0;
const b = (p: Partial<Book> = {}): Book => ({ id: String(id++), title: "T", author: "A", status: "gelesen", rating: 2, year: 2026, ...p });
const many = (n: number, p: Partial<Book> = {}) => Array.from({ length: n }, () => b(p));

describe("lesetyp", () => {
  it("unter 3 Büchern keiner, Abgebrochene zählen nicht", () => {
    expect(lesetyp([b(), b(), b({ rating: 0 })])).toBeNull();
  });
  it("stärkstes Genre gewinnt", () => {
    const t = lesetyp([...many(6, { genre: "Fantasy" }), ...many(4, { genre: "Krimi & Thriller" })]);
    expect(t).toEqual({ nr: 1, name: "Delulu in a Fantasy World", value: "60 % Fantasy" });
    expect(lesetyp(many(4, { genre: "Horror" }))?.nr).toBe(5);
  });
  it("Romantasy zählt für Fantasy und Romance", () => {
    expect(lesetyp([...many(3, { genre: "Romantasy" }), ...many(2, { genre: "Liebesroman" })])?.nr).toBe(3);
  });
  it("Seiten, Menge und Tempo", () => {
    expect(lesetyp(many(4, { pages: 800, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 15, value: "Ø 800 Seiten" });
    expect(lesetyp(many(4, { pages: 100, genre: "Gegenwartsroman" }))?.nr).toBe(16);
    expect(lesetyp(many(40, { genre: "Gegenwartsroman" }))?.nr).toBe(10);
    expect(lesetyp(many(4, { days: 90, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 11, value: "Ø 90 Tage pro Buch" });
  });
  it("dicke Fantasy wird Lore Obsessed, Wiederholer Refusing to Move On", () => {
    expect(lesetyp(many(4, { genre: "Fantasy", pages: 700 }))?.nr).toBe(17);
    expect(lesetyp([...many(3), ...many(3, { n: 2 })])).toMatchObject({ nr: 12, value: "3× noch mal gelesen" });
  });
  it("viele Genres ohne Schwerpunkt", () => {
    const genres = ["Fantasy", "Horror", "Klassiker", "Jugendbuch", "Liebesroman", "Science-Fiction", "Krimi & Thriller", "Gegenwartsroman"];
    expect(lesetyp(genres.map((genre) => b({ genre })))?.nr).toBe(14);
  });
  it("Bildpfad", () => expect(lesetypBild(7)).toBe("/lesetypen/07.webp"));
});
