import { describe, expect, it } from "vitest";

import { lesetyp, lesetypBild, lesetypSpruch } from "./lesetypen";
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
    expect(t).toEqual({ nr: 1, name: "Delulu in a Fantasy World" });
    expect(lesetyp(many(4, { genre: "Horror" }))?.nr).toBe(5);
  });
  it("Romantasy zählt für Fantasy und Romance", () => {
    expect(lesetyp([...many(3, { genre: "Romantasy" }), ...many(2, { genre: "Liebesroman" })])?.nr).toBe(3);
  });
  it("Seiten, Menge und Tempo", () => {
    expect(lesetyp(many(4, { pages: 800, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 15 });
    expect(lesetyp(many(4, { pages: 100, genre: "Gegenwartsroman" }))?.nr).toBe(16);
    expect(lesetyp(many(40, { genre: "Gegenwartsroman" }))?.nr).toBe(10);
    expect(lesetyp(many(4, { days: 90, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 11 });
  });
  it("dicke Fantasy wird Lore Obsessed, Wiederholer Refusing to Move On", () => {
    expect(lesetyp(many(4, { genre: "Fantasy", pages: 700 }))?.nr).toBe(17);
    expect(lesetyp([...many(3), ...many(3, { n: 2 })])).toMatchObject({ nr: 12 });
  });
  it("viele Genres ohne Schwerpunkt", () => {
    const genres = ["Fantasy", "Horror", "Klassiker", "Jugendbuch", "Liebesroman", "Science-Fiction", "Krimi & Thriller", "Gegenwartsroman"];
    expect(lesetyp(genres.map((genre) => b({ genre })))?.nr).toBe(14);
  });
  it("Autorinnen, Autoren, Länder, Reihen", () => {
    const g = { genre: "Gegenwartsroman" };
    expect(lesetyp(many(4, { ...g, authorGender: "w" }))).toMatchObject({ nr: 8 });
    expect(lesetyp(many(4, { ...g, authorGender: "m" }))?.nr).toBe(18);
    expect(lesetyp(["US", "DE", "JP", "NG", "FR", "BR"].map((authorCountry) => b({ ...g, authorCountry })))).toMatchObject({ nr: 9 });
    expect(lesetyp([...many(3, { ...g, series: "Rabe" }), ...many(2, g)])?.nr).toBe(13);
    // Unter 3 bekannten Geschlechtern zählt der Anteil nicht
    expect(lesetyp([...many(2, { ...g, authorGender: "w" }), ...many(2, g)])?.nr).not.toBe(8);
  });
  it("neue Typen 19–22", () => {
    expect(lesetyp(many(4, { genre: "Dystopie", pages: 300 }))?.nr).toBe(19);
    expect(lesetyp(many(4, { genre: "Graphic Novel" }))?.nr).toBe(22);
  });
  it("Lebenswerk: Mengen je Lesejahr, Re-Reads zählen als Buch", () => {
    const g = { genre: "Gegenwartsroman" };
    const years = (n: number, per: number, p: Partial<Book> = {}) => Array.from({ length: n }, (_, i) => many(per, { ...g, year: 2000 + i, ...p })).flat();
    // 40 Bücher, ein Viertel Horror: in einem Jahr Bookworm, über 5 Jahre gewinnt Horror
    const horror = (n: number) => [...years(n, 30 / n), ...years(n, 10 / n, { genre: "Horror" })];
    expect(lesetyp(horror(1), true)?.nr).toBe(10);
    expect(lesetyp(horror(5), true)?.nr).toBe(5);
    // 3 Bücher, alle zuletzt als Re-Read: im Jahr kein Typ, im Lebenswerk Refusing to Move On
    expect(lesetyp(many(3, { ...g, n: 2 }))).toBeNull();
    expect(lesetyp(many(3, { ...g, n: 2 }), true)?.nr).toBe(12);
  });
  it("Bildpfad", () => expect(lesetypBild(7)).toBe("/lesetypen/07.webp"));
});

describe("lesetypSpruch", () => {
  it("jeder Typ hat einen Spruch ohne Zahlen", () => {
    for (let nr = 1; nr <= 22; nr++) expect(lesetypSpruch(nr)).toMatch(/^\D+$/);
  });
});
