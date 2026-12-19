import { describe, expect, it } from "vitest";

import { lesetyp, lesetypBild, lesetypSpruch } from "./lesetypen";
import type { Book } from "./types";

let id = 0;
const b = (p: Partial<Book> = {}): Book => ({ id: String(id++), title: "T", author: "A", status: "gelesen", rating: 2, year: 2026, ...p });
const many = (n: number, p: Partial<Book> = {}) => Array.from({ length: n }, () => b(p));

describe("lesetyp", () => {
  it("unter 5 Büchern keiner, Abgebrochene zählen nicht", () => {
    expect(lesetyp(many(4))).toBeNull();
    expect(lesetyp([...many(4), b({ rating: 0 })])).toBeNull();
  });
  it("stärkstes Genre gewinnt", () => {
    const t = lesetyp([...many(6, { genre: "Fantasy" }), ...many(5, { genre: "Krimi & Thriller" })]);
    expect(t).toEqual({ nr: 1, name: "Delulu in a Fantasy World" });
    expect(lesetyp(many(5, { genre: "Horror" }))?.nr).toBe(5);
  });
  it("Romantasy zählt für Fantasy und Romance", () => {
    expect(lesetyp([...many(4, { genre: "Romantasy" }), ...many(2, { genre: "Liebesroman" })])?.nr).toBe(3);
  });
  it("Seiten, Menge und Tempo", () => {
    expect(lesetyp(many(5, { pages: 800, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 15 });
    expect(lesetyp(many(5, { pages: 100, genre: "Gegenwartsroman" }))?.nr).toBe(16);
    expect(lesetyp(many(40, { genre: "Gegenwartsroman" }))?.nr).toBe(10);
    expect(lesetyp(many(5, { days: 90, genre: "Gegenwartsroman" }))).toMatchObject({ nr: 11 });
  });
  it("dicke Fantasy wird Lore Obsessed, Wiederholer Refusing to Move On", () => {
    expect(lesetyp(many(5, { genre: "Fantasy", pages: 700 }))?.nr).toBe(17);
    expect(lesetyp([...many(5), ...many(5, { n: 2 })])).toMatchObject({ nr: 12 });
  });
  it("viele Genres ohne Schwerpunkt", () => {
    const genres = ["Fantasy", "Horror", "Klassiker", "Jugendbuch", "Liebesroman", "Science-Fiction", "Krimi & Thriller", "Gegenwartsroman"];
    expect(lesetyp(genres.map((genre) => b({ genre })))?.nr).toBe(14);
  });
  it("Autorinnen, Autoren, Länder, Reihen", () => {
    const g = { genre: "Gegenwartsroman" };
    expect(lesetyp(many(5, { ...g, authorGender: "w" }))).toMatchObject({ nr: 8 });
    expect(lesetyp(many(5, { ...g, authorGender: "m" }))?.nr).toBe(18);
    const lands = ["US", "GB", "JP", "NG", "FR", "BR", "IT", "ES"];
    expect(lesetyp([...lands, ...lands.slice(0, 4)].map((authorCountry) => b({ ...g, authorCountry })))).toMatchObject({ nr: 9 });
    // 5 Länder, 7 Länder oder Deutschland als Land reichen nicht
    expect(lesetyp(["US", "DE", "JP", "NG", "FR", "BR"].map((authorCountry) => b({ ...g, authorCountry })))?.nr).not.toBe(9);
    expect(lesetyp([...lands.slice(0, 7), "DE", "DE", "DE", "DE", "DE"].map((authorCountry) => b({ ...g, authorCountry })))?.nr).not.toBe(9);
    expect(lesetyp([...many(5, { ...g, series: "Rabe" }), ...many(2, g)])?.nr).toBe(13);
    // Eine Reihe mit nur 3 Bänden reicht nicht
    expect(lesetyp([...many(3, { ...g, series: "Rabe" }), ...many(3, g)])?.nr).not.toBe(13);
    // Reihen stehen hinter einem passenden Genre
    expect(lesetyp(many(6, { genre: "Fantasy", series: "Rabe" }))?.nr).toBe(1);
    // Unter 3 bekannten Geschlechtern zählt der Anteil nicht
    expect(lesetyp([...many(2, { ...g, authorGender: "w" }), ...many(2, g)])?.nr).not.toBe(8);
  });
  it("neue Typen 19–22", () => {
    expect(lesetyp(many(5, { genre: "Dystopie", pages: 300 }))?.nr).toBe(19);
    expect(lesetyp(many(5, { genre: "Graphic Novel" }))?.nr).toBe(22);
  });
  it("Lebenswerk: Mengen je Lesejahr, Re-Reads zählen als Buch", () => {
    const g = { genre: "Gegenwartsroman" };
    const years = (n: number, per: number, p: Partial<Book> = {}) => Array.from({ length: n }, (_, i) => many(per, { ...g, year: 2000 + i, ...p })).flat();
    // 30 Bücher in einem Jahr: Bookworm; verteilt auf 5 Jahre (6 je Jahr) nicht
    expect(lesetyp(years(1, 30), true)?.nr).toBe(10);
    expect(lesetyp(years(5, 6), true)?.nr).toBe(14);
    // 3 Bücher, alle zuletzt als Re-Read: im Jahr kein Typ, im Lebenswerk Refusing to Move On
    expect(lesetyp(many(5, { ...g, n: 2 }))).toBeNull();
    expect(lesetyp(many(5, { ...g, n: 2 }), true)?.nr).toBe(12);
  });
  it("nichts passt: Genre-Fluid, nicht Zufall", () => {
    expect(lesetyp([...many(3, { genre: "Fantasy" }), ...many(2, { genre: "Horror" }), ...many(2, { genre: "Klassiker" }), b({ genre: "Krimi & Thriller" })])?.nr).toBe(14);
  });
  it("Bildpfad", () => expect(lesetypBild(7)).toBe("/lesetypen/07.webp"));
});

describe("lesetypSpruch", () => {
  it("jeder Typ hat einen Spruch ohne Zahlen", () => {
    for (let nr = 1; nr <= 22; nr++) expect(lesetypSpruch(nr)).toMatch(/^\D+$/);
  });
});
