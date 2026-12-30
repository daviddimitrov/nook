import { describe, expect, it } from "vitest";

import { alsBuecher, neuesterTyp, paare, spectra } from "./dna";

const buch = (o: object) => ({ status: "gelesen" as const, rating: 2, year: 2025, ...o });

describe("spectra", () => {
  it("ohne Bücher keine Werte", () => {
    expect(spectra([]).every((s) => s.value === null)).toBe(true);
  });
  it("dick, großzügig, Sachbuch, Merkliste", () => {
    const books = alsBuecher([
      buch({ pages: 600, rating: 5, genre: "Sachbuch & Ratgeber" }),
      { status: "merk" },
    ]);
    const v = Object.fromEntries(spectra(books).map((s) => [s.right, s.value]));
    expect(v["dick"]).toBe(1);
    expect(v["großzügig"]).toBe(1);
    expect(v["Sachbuch"]).toBe(1);
    expect(v["Merkliste voll"]).toBeCloseTo(1 / 40);
    expect(v["viel Leser"]).toBe(0);
  });
  it("viel Leser je bekanntem Lesejahr, logarithmisch: 12 im Jahr ist schon weit rechts", () => {
    const books = alsBuecher([...Array.from({ length: 12 }, () => buch({})), buch({ year: null })]);
    const v = spectra(books).find((s) => s.right === "viel Leser")?.value ?? 0;
    expect(v).toBeGreaterThan(0.55);
  });
  it("paare nur mit Daten auf beiden Seiten", () => {
    const a = spectra(alsBuecher([buch({ pages: 150 })]));
    const b = spectra(alsBuecher([buch({ pages: 600 }), buch({ authorGender: "w" })]));
    const p = paare(a, b);
    expect(p.find((x) => x.right === "dick")).toMatchObject({ a: 0, b: 1 });
    expect(p.find((x) => x.right === "Autorinnen")).toBeUndefined();
  });
});

describe("neuesterTyp", () => {
  it("null unter 5 Büchern", () => {
    expect(neuesterTyp(alsBuecher([buch({})]))).toBeNull();
  });
  it("Typ des jüngsten Jahres mit mindestens 5 Büchern", () => {
    const books = alsBuecher(Array.from({ length: 5 }, () => buch({ year: 2024 })));
    expect(neuesterTyp(books)?.year).toBe(2024);
  });
  it("laufendes Jahr bleibt geheim, bis 31. Dezember", () => {
    const books = alsBuecher([...Array.from({ length: 5 }, () => buch({ year: 2026 })), ...Array.from({ length: 5 }, () => buch({ year: 2025 }))]);
    expect(neuesterTyp(books, Date.parse("2026-12-21"))?.year).toBe(2025);
    expect(neuesterTyp(books, Date.parse("2027-01-01"))?.year).toBe(2026);
    expect(neuesterTyp(books, new Date(2026, 11, 31).getTime())?.year).toBe(2026);
  });
});
