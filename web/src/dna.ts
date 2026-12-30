import { closedYear, firstYear, lifetime, readHours, readings, yearReview } from "./buecher";
import { lesetyp, type Lesetyp } from "./lesetypen";
import type { Book } from "./types";

/** Ein Spektrum: Wert 0 = links, 1 = rechts; null = noch keine Daten. */
export interface Spectrum {
  left: string;
  right: string;
  value: number | null;
}

const clamp = (x: number) => Math.min(1, Math.max(0, x));
const scale = (x: number, lo: number, hi: number) => clamp((x - lo) / (hi - lo));
const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const share = (xs: boolean[]) => (xs.length ? xs.filter(Boolean).length / xs.length : null);
const map = (x: number | null, f: (x: number) => number) => (x === null ? null : f(x));

const NONFICTION = ["Sachbuch & Ratgeber", "Biografie & Memoir"];

/** Zwei Lesungen überlappen, wenn beide Start und Ende haben und sich die Zeiträume schneiden. */
function parallelShare(books: Book[]): number | null {
  const span = books.flatMap((b) => (b.started && b.finished && readHours(b) ? [[Date.parse(b.started), Date.parse(b.finished)]] : []));
  if (!span.length) return null;
  return span.filter(([s, e], i) => span.some(([s2, e2], j) => i !== j && s < e2 && s2 < e)).length / span.length;
}

/** Lese-DNA über das Lebenswerk: alle gelesenen Bücher (je Buch die letzte Lesung) plus die Merkliste. Ohne KI, nur aus vorhandenen Daten. */
export function spectra(all: Book[]): Spectrum[] {
  const done = lifetime(readings(all)).books.filter((b) => (b.rating ?? 0) > 0);
  // Bücher pro Lesejahr nur aus Büchern mit bekanntem Jahr („Früher“ ist kein Jahr)
  const withYear = done.filter((b) => b.year);
  const years = new Set(withYear.map((b) => b.year)).size;
  const genres = new Map<string, number>();
  for (const b of done) if (b.genre) genres.set(b.genre, (genres.get(b.genre) ?? 0) + 1);
  const withGenre = done.filter((b) => b.genre).length;
  const days = done.flatMap((b) => (readHours(b) ? [(readHours(b) as number) / 24] : []));
  const women = done.flatMap((b) => (b.authorGender ? [b.authorGender === "w"] : []));
  const lands = done.flatMap((b) => (b.authorCountry ? [b.authorCountry !== "DE"] : []));
  const pages = done.flatMap((b) => (b.pages ? [b.pages] : []));
  const dated = done.map(firstYear).filter((y) => y > 0);
  const s = (left: string, right: string, value: number | null): Spectrum => ({ left, right, value });
  return [
    s("dünn", "dick", map(mean(pages), (x) => scale(x, 150, 600))),
    s("langsam", "schnell", map(mean(days), (x) => 1 - scale(x, 2, 30))),
    s("wenig Leser", "viel Leser", years ? scale(Math.log(withYear.length / years), Math.log(2), Math.log(40)) : null),
    s("Roman", "Sachbuch", withGenre ? done.filter((b) => NONFICTION.includes(b.genre ?? "")).length / withGenre : null),
    s("alt", "neu", map(mean(dated), (x) => scale(x, 1950, 2025))),
    s("Merkliste leer", "Merkliste voll", all.length ? scale(all.filter((b) => b.status === "merk").length, 0, 40) : null),
    s("einzeln", "parallel", map(parallelShare(done), (x) => clamp(x * 2))),
    s("streng", "großzügig", map(mean(done.map((b) => b.rating ?? 0)), (x) => scale(x, 2.5, 5))),
    s("Springer", "genre-treu", withGenre ? scale(Math.max(0, ...genres.values()) / withGenre, 0.15, 0.6) : null),
    s("Autoren", "Autorinnen", share(women)),
    s("deutsch", "international", share(lands)),
    s("Einzelbände", "Reihen", done.length ? clamp((2 * done.filter((b) => b.series).length) / done.length) : null),
  ];
}

/** Nur Spektren, zu denen beide Daten haben. */
export function paare(mine: Spectrum[], theirs: Spectrum[]): { left: string; right: string; a: number; b: number }[] {
  return mine.flatMap((m, i) => (m.value !== null && theirs[i].value !== null ? [{ left: m.left, right: m.right, a: m.value, b: theirs[i].value as number }] : []));
}

/** Lesetyp des jüngsten abgeschlossenen Jahres, für das einer feststeht, sonst null. Das laufende Jahr bleibt geheim bis 31. Dezember. */
export function neuesterTyp(all: Book[], now: number = Date.now()): { year: number; typ: Lesetyp } | null {
  for (const y of yearReview(readings(all))) {
    if (y.year > closedYear(now)) continue;
    const typ = lesetyp(y.books);
    if (typ) return { year: y.year, typ };
  }
  return null;
}

/** Bücher des Freunds (nur Zahlen, ohne Titel) als Book-Liste für dieselben Rechenwege wie bei mir. */
export const alsBuecher = (rows: Partial<Book>[]): Book[] =>
  rows.map((r, i) => ({ title: "", author: "", status: "merk" as const, ...r, id: String(i) }));
