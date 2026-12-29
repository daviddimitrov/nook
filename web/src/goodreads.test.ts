import { describe, expect, it } from "vitest";

import { goodreadsRows, parseCsv } from "./goodreads";

const CSV = `\uFEFFBook Id,Title,Author,ISBN,ISBN13,My Rating,Date Read,Exclusive Shelf,My Review
1,"The Martian (Mars, #1)",Andy Weir,"=""0553418025""","=""9780553418026""",5,2024/05/01,read,"Toll,
zwei Zeilen ""Zitat"""
2,Eva,Verena Keßler,"=""""","=""""",0,,to-read,
3,Weg,X,,,0,,dnf,
`;

describe("goodreads", () => {
  it("liest Felder mit Kommas, Umbrüchen und Anführungszeichen", () => {
    expect(parseCsv('a,"b,c"\r\n"d ""e""",f\n')).toEqual([["a", "b,c"], ['d "e"', "f"]]);
  });
  it("übersetzt den Export, eigene Regale fallen weg", () => {
    expect(goodreadsRows(CSV)).toEqual([
      { title: "The Martian (Mars, #1)", author: "Andy Weir", isbn: "0553418025", isbn13: "9780553418026", shelf: "read", stars: 5, read: "2024/05/01" },
      { title: "Eva", author: "Verena Keßler", isbn: "", isbn13: "", shelf: "to-read", stars: 0, read: "" },
    ]);
  });
  it("rundet halbe und viertel Sterne, 0 bleibt unbewertet", () => {
    const stars = (r: string) => goodreadsRows(`Title,Author,My Rating,Exclusive Shelf\nA,B,${r},read\n`)?.[0].stars;
    expect(["3.5", "3.25", "4.75", "0.25", "5", "0", ""].map(stars)).toEqual([4, 3, 5, 1, 5, 0, 0]);
  });
  it("erkennt fremde Dateien", () => {
    expect(goodreadsRows("Titel;Autor\nA;B")).toBeNull();
  });
});
