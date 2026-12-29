/** Goodreads-Import: CSV lesen (goodreads_library_export.csv), ohne React. */

/** neu, schon da, nicht gefunden, oder gelesen ohne Sterne: erst bewerten */
export type GoodreadsResult = "neu" | "da" | "fehlt" | "bewerten";

export type GoodreadsRow = { title: string; author: string; isbn: string; isbn13: string; shelf: string; stars: number; read: string };

/** CSV mit Anführungszeichen, Kommas und Zeilenumbrüchen in Feldern (Rezensionen). */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  const end = () => {
    row.push(field);
    field = "";
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        field += '"';
        i++;
      } else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") end();
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      end();
      rows.push(row);
      row = [];
    } else field += c;
  }
  if (field || row.length) {
    end();
    rows.push(row);
  }
  return rows.filter((r) => r.some((f) => f.trim()));
}

const SHELVES = ["read", "currently-reading", "to-read"];

/** Goodreads hat seit Oktober 2026 halbe und viertel Sterne, Purl nur ganze: 3,5 wird 4, 3,25 wird 3. */
const wholeStars = (n: number) => (n ? Math.max(1, Math.round(n)) : 0);

/** Nur die drei festen Regale; null, wenn die Datei kein Goodreads-Export ist. */
export function goodreadsRows(text: string): GoodreadsRow[] | null {
  const [head, ...rows] = parseCsv(text.replace(/^\uFEFF/, ""));
  const col = (name: string) => head?.indexOf(name) ?? -1;
  const [t, a, i10, i13, r, s, d] = ["Title", "Author", "ISBN", "ISBN13", "My Rating", "Exclusive Shelf", "Date Read"].map(col);
  if (t < 0 || s < 0) return null;
  const isbn = (v = "") => v.replace(/[^\dXx]/g, ""); // Goodreads schreibt ="0553418025"
  return rows
    .map((x) => ({ title: x[t]?.trim() ?? "", author: x[a]?.trim() ?? "", isbn: isbn(x[i10]), isbn13: isbn(x[i13]), shelf: x[s]?.trim() ?? "", stars: wholeStars(Number(x[r]) || 0), read: x[d]?.trim() ?? "" }))
    .filter((x) => x.title && SHELVES.includes(x.shelf));
}

const FLAG = "purl.goodreads";
/** Blase „Bücher von Goodreads holen?“: nur nach dem Registrieren, weg nach Tippen oder X. shortcut: je Gerät. */
export const goodreadsBubble = () => localStorage.getItem(FLAG) === "1";
export const offerGoodreads = () => localStorage.setItem(FLAG, "1");
export const dropGoodreads = () => localStorage.removeItem(FLAG);
