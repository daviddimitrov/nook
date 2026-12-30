/** Fachlogik für Bücher ohne React. */

import { fmtDate } from "./dates";
import type { BookNote, Book, BookHit } from "./types";

/** Feste Genre-Liste, gleich wie GENRE_LIST im Backend: jedes Buch hat genau eins. */
export const GENRES = [
  "Fantasy",
  "Romantasy",
  "Science-Fiction",
  "Dystopie",
  "Liebesroman",
  "Krimi & Thriller",
  "Horror",
  "Klassiker",
  "Gegenwartsroman",
  "Historischer Roman",
  "Western",
  "Graphic Novel",
  "Kinderbuch",
  "Jugendbuch",
  "Biografie & Memoir",
  "Sachbuch & Ratgeber",
];

/** Drei Genre-Knöpfe im Buch-Menü: KI-Top-3 in fester Reihenfolge; ein selbst gewähltes Genre außerhalb rückt nach vorn. */
export function genreChoices(b: Pick<Book, "genre" | "genres">): string[] {
  const top = (b.genres ?? []).slice(0, 3);
  return !b.genre || top.includes(b.genre) ? top : [b.genre, ...top.slice(0, 2)];
}

/** Allgemeine Genres, nur wenn nichts Spezifischeres passt. */
export const FALLBACK_GENRES = ["Jugendbuch", "Gegenwartsroman"];

/** Regalbretter, beste zuerst; null = noch mit den alten Herzen, wartet aufs Neu-Bewerten. */
export const SHELVES: { name: string; rating: number | null }[] = [
  { name: "Lieblingsbücher", rating: 5 },
  { name: "Sehr gut", rating: 4 },
  { name: "Gut", rating: 3 },
  { name: "Okay", rating: 2 },
  { name: "Geht so", rating: 1 },
  { name: "Abgebrochen", rating: 0 },
  { name: "Noch nicht neu bewertet", rating: null },
];

/** Gelesene Bücher ohne Sterne (Bewertung vor dem 28.12.2026 waren Herzen), neueste zuerst. */
export const unrated = (books: Book[]) => books.filter((b) => b.status === "gelesen" && b.rating == null).sort((a, b) => (b.year ?? 0) - (a.year ?? 0));

/** Nachname zum Sortieren: letztes Wort des ersten Autors („Sarah Kuttner“, „A. B & C. D“ → erster). */
export const authorKey = (author: string) => (author.split(/,| & | und /)[0].trim().split(/\s+/).pop() ?? "").toLowerCase();

const authorThenYear = (a: Book, b: Book) => authorKey(a.author).localeCompare(authorKey(b.author), "de") || (a.year ?? 0) - (b.year ?? 0);

/** Vergleich beim Bewerten: bis zu 3 eigene Bücher dieser Stufe, gleicher Autor zuerst, dann gleiches Genre, darin neueste Bewertung zuerst. */
export const compareWith = <T extends Pick<Book, "id" | "author" | "rating" | "ratedAt" | "genre">>(books: T[], rating: number, now?: { id: string; author: string; genre?: string | null }): T[] => {
  const near = (b: T) => (now && authors(b.author).some((n) => authors(now.author).includes(n)) ? 2 : 0) + Number(!!now?.genre && b.genre === now.genre);
  return books
    .filter((b) => b.rating === rating && b.id !== now?.id)
    .sort((a, b) => near(b) - near(a) || (b.ratedAt ?? "").localeCompare(a.ratedAt ?? ""))
    .slice(0, 3);
};

/** Gelesenes je Sterne-Stufe, zuletzt Gelesenes zuerst. Leere Regale fallen weg. */
export function shelves(books: Book[], byAuthor = false): { name: string; rating: number | null; books: Book[] }[] {
  const read = books.filter((b) => b.status === "gelesen").sort(byAuthor ? authorThenYear : (a, b) => (b.year ?? 0) - (a.year ?? 0));
  return SHELVES.map((s) => ({ ...s, books: read.filter((b) => (b.rating ?? null) === s.rating) })).filter((s) => s.books.length);
}

/** Jede Lesung als eigenes Buch fürs Regal und den Rückblick, alle mit der einen Bewertung des Buchs; n = wievielte Lesung.
 * Liest man ein Buch zweimal im selben Jahr, zählt dort nur die letzte Lesung. */
export function readings(books: Book[]): Book[] {
  return books.flatMap((b) => {
    const all = [...(b.reads ?? []), ...(b.status === "gelesen" ? [{ ...b, crown: !!b.crown }] : [])];
    return all
      .map((r, i) => ({ ...b, ...r, status: "gelesen" as const, n: i + 1 }))
      .filter((r, i, list) => !list.slice(i + 1).some((x) => x.year === r.year));
  });
}

/** „erscheint 12. März 2027“, „erschienen 2024“ oder leer. Google liefert Jahr, Jahr-Monat oder Datum. */
export function publishedText(published: string | null | undefined, now: number = Date.now()): string {
  if (!published) return "";
  const today = new Date(now).toISOString().slice(0, 10);
  if (published.length === 10 && published > today) return `erscheint ${fmtDate(published, true, now)}`;
  if (published.length === 7 && published >= today.slice(0, 7)) return `erscheint im ${monthName(published)} ${published.slice(0, 4)}`;
  if (published.slice(0, 4) > today.slice(0, 4)) return `erscheint ${published.slice(0, 4)}`;
  return `erschienen ${published.slice(0, 4)}`;
}

/** Stunden vom Start bis zum Ende, beim Nachtrag aus den Tagen. Unter 1 Stunde oder ganz ohne Dauer null. */
export function readHours(b: Book): number | null {
  if (!b.started || !b.finished) return b.days ? b.days * 24 : null;
  // Alte Starts sind nur ein Tag: dann ab 0 Uhr
  const at = (s: string) => new Date(s.length === 10 ? `${s}T00:00` : s).getTime();
  const h = (at(b.finished) - at(b.started)) / 36e5;
  return h >= 1 ? h : null;
}

/** Unter 24 Stunden „5 Std.“, sonst gerundete Tage. */
export function durationText(h: number): string {
  if (h < 24) return `${Math.round(h)} Std.`;
  const d = Math.round(h / 24);
  return `${d} ${d === 1 ? "Tag" : "Tage"}`;
}

/** Längste und kürzeste Lektüre der gelesenen Bücher (ohne abgebrochene), Gleichstand nach angezeigter Dauer. Unter 2 Büchern mit Dauer leer. */
export function extremes(books: Book[]): { longest: Book[]; shortest: Book[]; long: string; short: string } | null {
  const timed = books.filter((b) => (b.rating ?? 0) > 0 && readHours(b) != null).sort((a, b) => (readHours(b) as number) - (readHours(a) as number));
  if (timed.length < 2) return null;
  const text = (b: Book) => durationText(readHours(b) as number);
  const long = text(timed[0]);
  const short = text(timed[timed.length - 1]);
  return { longest: timed.filter((b) => text(b) === long), shortest: timed.filter((b) => text(b) === short), long, short };
}

/** Seiten im Jahr: Summe der gelesenen Bücher (ohne abgebrochene) und dickstes/dünnstes, ab 2 Büchern mit Seitenzahl. */
export function pageStats(books: Book[]): { total: number; books: Book[]; thickest: Book[]; thinnest: Book[] } | null {
  const known = books.filter((b) => (b.rating ?? 0) > 0 && b.pages).sort((a, b) => (b.pages as number) - (a.pages as number));
  if (known.length < 2) return null;
  const max = known[0].pages;
  const min = known[known.length - 1].pages;
  return { total: known.reduce((s, b) => s + (b.pages as number), 0), books: known, thickest: known.filter((b) => b.pages === max), thinnest: known.filter((b) => b.pages === min) };
}

/** Höhe des Stapels in cm: je Seite 0,07 mm Papier, je Buch 3 mm Einband. */
export function stackCm(pages: number, books: number): number {
  return Math.max(1, Math.round(pages * 0.007 + books * 0.3));
}

/** Stapelhöhe in cm aus gelesenen Büchern (ohne abgebrochene), 0 ohne Seitenzahlen. */
export function stackOf(books: Pick<Book, "rating" | "pages">[]): number {
  const known = books.filter((b) => (b.rating ?? 0) > 0 && b.pages);
  return known.length ? stackCm(known.reduce((s, b) => s + (b.pages as number), 0), known.length) : 0;
}

export function heightText(cm: number): string {
  return cm < 100 ? `${cm} cm` : `${(cm / 100).toLocaleString("de-DE", { maximumFractionDigits: 2 })} m`;
}

/** Feste Beispiele für die Stapelhöhe, Höhe in cm. */
export const HEIGHT_EXAMPLES: [number, string][] = [
  [3, "eine Kirschtomate"],
  [4, "eine Erdbeere"],
  [6, "eine Kiwi"],
  [8, "ein Apfel"],
  [9, "eine Orange"],
  [20, "eine Banane"],
  [25, "eine Gurke"],
  [30, "eine Ananas"],
  [40, "ein Huhn"],
  [60, "ein Kürbis"],
  [75, "eine Ziege"],
  [80, "ein Schaf"],
  [90, "ein Schwein"],
  [140, "eine Kuh"],
  [165, "ein Pferd"],
  [180, "ein Lama"],
  [205, "eine Tür"],
  [250, "ein aufgerichteter Braunbär"],
  [300, "ein Elefant"],
  [305, "ein Basketballkorb"],
  [400, "ein Apfelbaum"],
  [440, "ein Doppeldeckerbus"],
  [550, "eine Giraffe"],
  [600, "eine Straßenlaterne"],
  [800, "ein Einfamilienhaus"],
  [2500, "eine Eiche"],
  [4500, "ein Kirchturm"],
  [9300, "die Freiheitsstatue"],
];

/** Das Beispiel mit der ähnlichsten Höhe (im Verhältnis, nicht im Abstand). */
export function heightExample(cm: number): string {
  const near = (h: number) => Math.abs(Math.log(h / cm));
  return HEIGHT_EXAMPLES.reduce((best, x) => (near(x[0]) < near(best[0]) ? x : best))[1];
}

/** Nachbarjahr in der Liste der Lesejahre (neuestes zuerst): dir -1 = neueres, +1 = älteres. Null am Rand. */
export function neighborYear(years: number[], year: number, dir: -1 | 1): number | null {
  const i = years.indexOf(year);
  return i < 0 ? null : (years[i + dir] ?? null);
}

/** Wisch-Richtung aus Fingerweg: nur deutlich waagerecht zählt. */
export function swipeDir(dx: number, dy: number): -1 | 1 | null {
  if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.5) return null;
  return dx < 0 ? 1 : -1;
}

export interface BookYear {
  year: number;
  read: number;
  aborted: number;
  /** Noch nicht neu bewertet: zählt nur im Regal, nicht im Rückblick */
  open: number;
  highlights: Book[];
  books: Book[];
}

/** Jahresrückblick je Lesejahr, neuestes zuerst: gelesen (1–5 Sterne), abgebrochen, Highlights (5 Sterne). */
export function yearReview(books: Book[]): BookYear[] {
  const done = books.filter((b) => b.status === "gelesen" && b.year);
  const years = [...new Set(done.map((b) => b.year as number))].sort((a, b) => b - a);
  return years.map((year) => {
    const all = done.filter((b) => b.year === year);
    const inYear = all.filter((b) => b.rating != null);
    return {
      year,
      read: inYear.filter((b) => (b.rating ?? 0) > 0).length,
      aborted: inYear.filter((b) => b.rating === 0).length,
      open: all.length - inYear.length,
      highlights: inYear.filter((b) => b.rating === 5),
      books: inYear,
    };
  });
}

/** Lebenswerk: alle gelesenen Bücher aller Jahre wie ein einziges Jahr (year 0), jedes Buch nur einmal (letzte Lesung). */
export function lifetime(books: Book[]): BookYear {
  const done = books.filter((b, i, list) => b.status === "gelesen" && b.rating != null && !list.slice(i + 1).some((x) => x.id === b.id));
  return {
    year: 0,
    read: done.filter((b) => (b.rating ?? 0) > 0).length,
    aborted: done.filter((b) => b.rating === 0).length,
    open: 0,
    highlights: done.filter((b) => b.rating === 5),
    books: done,
  };
}

/** Jüngstes Jahr mit fertigem Rückblick: ab 31. Dezember das laufende, sonst das Vorjahr. */
export function closedYear(now: number = Date.now()): number {
  const d = new Date(now);
  return d.getMonth() === 11 && d.getDate() === 31 ? d.getFullYear() : d.getFullYear() - 1;
}

/** Am 31. Dezember und im Januar das Jahr, dessen Rückblick die Startseite zeigt, sonst null. */
export function reviewYear(now: number = Date.now()): number | null {
  const year = closedYear(now);
  const d = new Date(now);
  return d.getMonth() === 0 || year === d.getFullYear() ? year : null;
}

/** Prompt für Claude: nächstes Buch finden aus Skala und allen Büchern (Titel – Autor – Lesejahr – Wertung). */
export function recommendPrompt(books: Book[]): string {
  const rating = (b: Book) => (b.rating == null ? "noch nicht bewertet" : b.rating === 0 ? "abgebrochen" : `${b.rating} ${b.rating === 1 ? "Stern" : "Sterne"}`);
  const line = (b: Book, what: string) => `- ${b.title} – ${b.author || "?"} – ${what}`;
  const read = books.filter((b) => b.status === "gelesen").sort((a, b) => (b.year ?? 0) - (a.year ?? 0) || (b.rating ?? 0) - (a.rating ?? 0));
  const reading = books.filter((b) => b.status === "lese");
  const wish = books.filter((b) => b.status === "merk");
  return [
    "Hilf mir, mein nächstes Buch zu finden. Ich lese nur auf Deutsch, schlag also Bücher vor, die es auf Deutsch gibt, mit deutschem Titel.",
    "Schau dir an, was mir gefallen hat und was nicht, erkläre kurz die Muster, die du siehst, und schlag mir 5 Bücher vor, jeweils mit einem Satz, warum sie zu mir passen. Keine Bücher, die unten schon stehen.",
    "",
    "Skala: 5 Sterne = Lieblingsbuch, 4 = sehr gut, 3 = gut, 2 = okay, 1 = geht so, abgebrochen = nicht zu Ende gelesen, hat mir nicht gefallen.",
    "",
    "Gelesen (Titel – Autor – Lesejahr – Wertung):",
    ...read.map((b) => line(b, `${b.year ?? "?"} – ${rating(b)}`)),
    ...(reading.length ? ["", "Lese ich gerade:", ...reading.map((b) => line(b, "läuft"))] : []),
    ...(wish.length ? ["", "Steht schon auf meiner Merkliste:", ...wish.map((b) => line(b, "gemerkt"))] : []),
  ].join("\n");
}

const DAY = 864e5;
const midnight = (t: number | string) => {
  const d = typeof t === "string" ? new Date(`${t.slice(0, 10)}T00:00`) : new Date(t);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
};

/** Volle Tage seit dem Anfangen, am selben Tag 0. */
export function daysSince(started: string, now: number = Date.now()): number {
  return Math.max(0, Math.round((midnight(now) - midnight(started)) / DAY));
}

/** Lesetage fürs Cover: „heute“, „1 Tag“, „10 Tage“. */
export function daysText(started: string, now: number = Date.now()): string {
  const d = daysSince(started, now);
  return d === 0 ? "heute" : durationText(d * 24);
}

/** „seit heute“, „seit gestern“, „seit 7 Tagen“ ab dem Tag, an dem du angefangen hast. */
export function sinceText(started: string | null | undefined, now: number = Date.now()): string {
  if (!started) return "";
  const d = daysSince(started, now);
  if (d === 0) return "seit heute";
  return d === 1 ? "seit gestern" : `seit ${d} Tagen`;
}

const monthName = (ym: string) => new Date(`${ym}-01T00:00`).toLocaleDateString("de-DE", { month: "long" });

/** Ab 12 Monaten in gerundeten Jahren. */
const roundedMonths = (m: number) => (m < 12 ? `${m} Monate` : m < 18 ? "1 Jahr" : `${Math.round(m / 12)} Jahre`);

/** Bis zum Erscheinen, je ferner desto gröber: „morgen“, bis 13 Tage „12 Tage“, dann „3 Wochen“, ab 53 Tagen „2 Monate“, ab knapp 12 Monaten „1 Jahr“. Nur Monat bekannt „Januar“, nur Jahr „2027“. */
export function countdown(published: string | null | undefined, now: number = Date.now()): string {
  if (!published) return "";
  if (published.length === 4) return Number(published) > new Date(now).getFullYear() ? published : "";
  if (published.length === 7) {
    const m = (Number(published.slice(0, 4)) - new Date(now).getFullYear()) * 12 + Number(published.slice(5)) - 1 - new Date(now).getMonth();
    if (m < 0) return "";
    return m < 12 ? monthName(published) : roundedMonths(m);
  }
  if (published.length !== 10) return "";
  const d = Math.round((midnight(published) - midnight(now)) / DAY);
  if (d <= 0) return "";
  if (d === 1) return "morgen";
  if (d < 14) return `${d} Tage`;
  const weeks = Math.round(d / 7);
  return weeks < 8 ? `${weeks} Wochen` : roundedMonths(Math.round(d / 30.44));
}

/** Merkliste: bald Erscheinendes zuerst, das nächste ganz vorn. Danach alles andere in alter Reihenfolge. */
export function wishlist(books: Book[], now: number = Date.now()): Book[] {
  // Ohne Tag hinter allen genauen Terminen desselben Monats, ohne Monat hinter allen des Jahres
  const key = (b: Book) => (countdown(b.published, now) ? `${b.published}-99-99`.slice(0, 10) : "9999-99-99");
  return books.filter((b) => b.status === "merk").sort((a, b) => key(a).localeCompare(key(b)));
}

export interface Bar {
  book: Book;
  /** Anteil am Jahr, 0 bis 1 */
  from: number;
  to: number;
}

/** Zeitleiste fürs Lesejahr: nur Bücher mit echtem Start und Ende. Unter 3 solchen Büchern null (alte Jahre haben keine Daten). */
export function timeline(books: Book[], year: number): { bars: Bar[]; pauseWeeks: number } | null {
  const start = new Date(year, 0, 1).getTime();
  const span = new Date(year + 1, 0, 1).getTime() - start;
  const at = (s: string) => new Date(s.length === 10 ? `${s}T00:00` : s).getTime();
  const pos = (s: string) => Math.min(1, Math.max(0, (at(s) - start) / span));
  const bars = books
    .filter((b) => b.year === year && b.started && b.finished && readHours(b) != null)
    .map((b) => ({ book: b, from: pos(b.started as string), to: pos(b.finished as string) }))
    .sort((a, b) => a.from - b.from);
  if (bars.length < 3) return null;
  // Längste Zeit ohne offenes Buch, in ganzen Wochen
  let end = bars[0].to;
  let gap = 0;
  for (const b of bars.slice(1)) {
    gap = Math.max(gap, b.from - end);
    end = Math.max(end, b.to);
  }
  return { bars, pauseWeeks: Math.floor((gap * span) / (7 * DAY)) };
}

export interface Shared {
  title: string;
  cover?: string | null;
  mine: number;
  theirs: number;
}

const same = (t: string) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

// Gleiches Buch in anderer Ausgabe: Untertitel zählt nicht
const base = (t: string) => same(t.split(/[:(\u2013]/)[0]);

type Ident = { title: string; author?: string | null; id?: string; googleId?: string };
const surnames = (a?: string | null) => (a ?? "").split(",").map((n) => same(n.trim().split(/\s+/).pop() ?? "")).filter(Boolean);

/** Nachname + erster Buchstabe je Autor: „J. K. Rowling“ = „Joanne K. Rowling“, aber Thomas ≠ Heinrich Mann.
 * shortcut: Andy und Alison Weir gelten als gleich, erst bei echten Verwechslungen ganze Vornamen vergleichen. */
const authorId = (n: string) => same(n.split(/\s+/).pop() ?? "") + " " + same(n[0]);
const authorNames = (a?: string | null) => (a ?? "").split(/,| & | und /).map((n) => n.trim()).filter(Boolean);
const authors = (a?: string | null) => authorNames(a).map(authorId);

/** Gleiches Buch: gleiche Google-ID, sonst gleicher Titel (ohne Untertitel) und ein gemeinsamer Autoren-Nachname. Fehlt ein Autor, reicht der Titel. */
export function sameBook(a: Ident, b: Ident): boolean {
  const ia = a.id ?? a.googleId, ib = b.id ?? b.googleId;
  if (ia && ia === ib) return true;
  if (base(a.title) !== base(b.title)) return false;
  const sa = surnames(a.author), sb = surnames(b.author);
  return !sa.length || !sb.length || sa.some((n) => sb.includes(n));
}

/** Mein Eintrag zu einem fremden Buch (auch andere Ausgabe). Gelesen gewinnt. */
export function myCopy(books: Book[], hit: Ident): Book | undefined {
  const same = books.filter((b) => sameBook(b, hit));
  return same.find((b) => b.status === "gelesen") ?? same[0];
}

/** Bücher, die ihr beide im Jahr gelesen habt (gleicher Titel), und das mit den verschiedensten Sternen (ab 3 Unterschied). */
export function bothRead(mine: Book[], theirs: { title: string; rating?: number | null }[]): { both: Shared[]; apart: Shared | null } {
  const both = mine.flatMap((m) => {
    const t = theirs.find((x) => same(x.title) === same(m.title));
    return t && m.rating != null && t.rating != null ? [{ title: m.title, cover: m.cover, mine: m.rating, theirs: t.rating }] : [];
  });
  const apart = [...both].sort((a, b) => Math.abs(b.mine - b.theirs) - Math.abs(a.mine - a.theirs))[0];
  return { both, apart: apart && Math.abs(apart.mine - apart.theirs) >= 3 ? apart : null };
}

type Friend = { name: string; avatar?: string; books: { title: string; rating?: number | null }[] };

/** Freunde-Seiten im Rückblick: Rangliste (gelesen, ohne Abbrüche), mit Freunden gelesene Bücher (meiste Freunde zuerst), Podest (meiste gemeinsame) und der größte Streit. */
export function friendsRound(mine: Book[], friends: Friend[]) {
  const count = (books: { rating?: number | null }[]) => books.filter((b) => (b.rating ?? 0) > 0).length;
  const ranking = [{ name: "Du", avatar: undefined as string | undefined, me: true, n: count(mine) }, ...friends.map((f) => ({ name: f.name, avatar: f.avatar, me: false, n: count(f.books) }))].sort((a, b) => b.n - a.n);
  const shared = new Map<string, { title: string; cover?: string | null; friends: Friend[] }>();
  let apart: { name: string; title: string; diff: number } | null = null;
  const podium = friends
    .map((f) => {
      const r = bothRead(mine, f.books);
      for (const b of r.both) {
        const key = same(b.title);
        shared.set(key, { title: b.title, cover: b.cover, friends: [...(shared.get(key)?.friends ?? []), f] });
      }
      const diff = r.apart ? Math.abs(r.apart.mine - r.apart.theirs) : 0;
      if (r.apart && diff > (apart?.diff ?? 0)) apart = { name: f.name, title: r.apart.title, diff };
      return { name: f.name, avatar: f.avatar, n: r.both.length };
    })
    .filter((f) => f.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, 3);
  const together = [...shared.values()].sort((a, b) => b.friends.length - a.friends.length);
  return { ranking, together, podium, apart: apart as { name: string; title: string } | null };
}

/** Cover fürs Teilen-Bild: Highlights zuerst, dann nach Sternen, höchstens 5. */
export function shareFan(books: Book[]): Book[] {
  return books
    .filter((b) => (b.rating ?? 0) > 0)
    .sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0))
    .slice(0, 5);
}

const liked = (books: Book[]) => books.filter((b) => (b.rating ?? 0) > 0);

/** Gruppen nach Schlüssel, größte zuerst. */
function groups(books: Book[], by: (b: Book) => string): { key: string; books: Book[] }[] {
  const map = new Map<string, Book[]>();
  for (const b of books) map.set(by(b), [...(map.get(by(b)) ?? []), b]);
  return [...map].map(([key, list]) => ({ key, books: list })).sort((a, b) => b.books.length - a.books.length);
}

/** Häufigstes Genre der gelesenen Bücher. Erst ab 3 Büchern mit Genre und 2 im selben. */
export function topGenre(books: Book[]): { genre: string; books: Book[] } | null {
  const withGenre = liked(books).filter((b) => b.genre);
  if (withGenre.length < 3) return null;
  const all = groups(withGenre, (b) => b.genre as string);
  // Ausweich-Genres verlieren bei Gleichstand gegen spezifischere
  const top = all.find((g) => g.books.length === all[0].books.length && !FALLBACK_GENRES.includes(g.key)) ?? all[0];
  return top.books.length >= 2 ? { genre: top.key, books: top.books } : null;
}

/** Autor:in mit den meisten gelesenen Büchern (mindestens 2), bei Gleichstand mehr Sterne. */
export function authorOfYear(books: Book[]): { author: string; books: Book[] } | null {
  const stars = (list: Book[]) => list.reduce((n, b) => n + (b.rating ?? 0), 0);
  const top = groups(liked(books).filter((b) => b.author), (b) => b.author).sort((a, b) => b.books.length - a.books.length || stars(b.books) - stars(a.books))[0];
  return top && top.books.length >= 2 ? { author: top.key, books: top.books } : null;
}

/** Auszeichnung für einen Lieblingsautor, mit Begründung. */
export interface Award {
  icon: string;
  title: string;
  why: string;
  name: string;
  /** Beste zuerst */
  books: Book[];
}

const mean = (list: number[]) => list.reduce((n, x) => n + x, 0) / list.length;
const stars1 = (n: number) => n.toLocaleString("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Lieblingsautoren: Auszeichnungen für alle ab 3 gelesenen Büchern (ohne abgebrochene); bei mehreren Autoren zählt ein Buch für jeden.
 * Dieselbe Person kann mehrere gewinnen. Ohne sinnvolle Auswahl gibt es den Titel nicht: Mindestwert verfehlt, Gleichstand oder nur eine Person im Rennen. */
export function favoriteWriters(books: Book[], thisYear = new Date().getFullYear()): Award[] {
  const map = new Map<string, { name: string; books: Book[] }>();
  for (const b of liked(books))
    for (const name of authorNames(b.author)) {
      const a = map.get(authorId(name)) ?? { name, books: [] };
      a.books.push(b);
      map.set(authorId(name), a);
    }
  const all = [...map.values()]
    .filter((a) => a.books.length >= 3)
    .map((a) => {
      const star = (list: Book[]) => mean(list.map((b) => b.rating ?? 0));
      // Alle Lesungen je Buch; liest man es gerade erneut, ist b schon die letzte aus reads
      const reads = a.books.map((b) => [...(b.reads ?? []), ...((b.reads?.length ?? 0) < (b.n ?? Infinity) ? [b] : [])]);
      const perBook = reads.map((list) => [...new Set(list.map((r) => r.year ?? 0))]);
      const years = [...new Set(perBook.flat())].filter(Boolean).sort((x, y) => x - y);
      const [binge, bingeYear] = years.map((y) => [perBook.filter((p) => p.includes(y)).length, y]).sort((x, y) => y[0] - x[0])[0] ?? [0, 0];
      // Erste gegen letzte Lesejahre, ein mittleres Jahr zählt nicht mit
      const half = Math.floor(years.length / 2);
      const early = a.books.filter((b) => years.slice(0, half).includes(b.year ?? 0));
      const late = a.books.filter((b) => years.slice(years.length - half).includes(b.year ?? 0));
      const best = a.books.sort((x, y) => (y.rating ?? 0) - (x.rating ?? 0));
      return {
        name: a.name,
        books: best,
        n: best.length,
        avg: star(best),
        top: best[0].rating ?? 0,
        low: best[best.length - 1].rating ?? 0,
        first: years[0] ?? 0,
        last: years[years.length - 1] ?? 0,
        // Ein Buch ohne Lesejahr könnte früher oder mitten in der Pause gelesen sein
        dated: !perBook.flat().includes(0),
        pause: Math.max(0, ...years.slice(1).map((y, i) => y - years[i])),
        again: reads.reduce((n, list) => n + list.length - 1, 0),
        crowns: reads.flat().filter((r) => r.crown).length,
        binge,
        bingeYear,
        rise: early.length >= 2 && late.length >= 2 ? [star(early), star(late)] : [0, 0],
      };
    });
  type A = (typeof all)[number];
  // Höchster Wert gewinnt; min = ab wann der Titel etwas aussagt
  const award = (icon: string, title: string, min: number, score: (a: A) => number, why: (a: A) => string): Award[] => {
    const best = Math.max(min, ...all.map(score));
    const won = all.filter((a) => score(a) === best);
    return all.length > 1 && won.length === 1 ? [{ icon, title, why: why(won[0]), name: won[0].name, books: won[0].books }] : [];
  };
  // Nachkommaanteil entscheidet bei Gleichstand: mehr Bücher bzw. bessere Noten
  return [
    ...award("star-fill", "Beste Noten", 4, (a) => a.avg + a.n / 1e4, (a) => `${stars1(a.avg)} Sterne im Schnitt`),
    ...award("stack", "Am meisten gelesen", 3, (a) => a.n, (a) => `${a.n} Bücher`),
    ...award("heart-fill", "Längste Treue", 2, (a) => a.last - a.first, (a) => `${a.first} bis ${a.last}`),
    ...award("hand-thumbs-up-fill", "Nie enttäuscht", 3, (a) => (a.low >= 4 ? a.n + a.avg / 10 : 0), () => "Nie unter 4 Sternen"),
    ...award("award-fill", "Kronensammler", 2, (a) => a.crowns, (a) => `${a.crowns}-mal Buch des Jahres`),
    ...award("fire", "Binge", 3, (a) => a.binge, (a) => `${a.binge} Bücher in ${a.bingeYear}`),
    ...award("arrow-repeat", "Wiederholungstäter", 2, (a) => a.again, (a) => `${a.again}-mal noch mal gelesen`),
    ...award("graph-up-arrow", "Wird immer besser", 1, (a) => a.rise[1] - a.rise[0], (a) => `Erst ${stars1(a.rise[0])}, jetzt ${stars1(a.rise[1])} Sterne`),
    ...award("binoculars-fill", "Neuentdeckung", 3, (a) => (a.dated && a.first >= thisYear - 1 ? a.n + a.avg / 10 : 0), (a) => `Neu seit ${a.first}`),
    ...award("arrow-counterclockwise", "Comeback", 3, (a) => (a.dated ? a.pause : 0), (a) => `Nach ${a.pause} Jahren Pause`),
    ...award("activity", "Achterbahn", 3, (a) => a.top - a.low + a.n / 1e4, (a) => `Von ${a.low} bis ${a.top} Sterne`),
    ...award("heartbreak-fill", "Hassliebe", 4, (a) => (a.avg < 3 ? a.n + (3 - a.avg) / 10 : 0), (a) => `${a.n} Bücher, nur ${stars1(a.avg)} Sterne`),
  ];
}

/** Erstes Erscheinungsjahr: Open Library kennt die Erstausgabe, Google oft nur die gelesene Neuauflage. Das frühere zählt. */
export function firstYear(b: Book): number {
  const years = [b.firstYear, Number(b.published?.slice(0, 4))].filter((y): y is number => !!y);
  return years.length ? Math.min(...years) : 0;
}

/** Ältestes und neuestes Buch nach Erscheinungsjahr und der Schnitt. Erst ab 3 Büchern mit Jahr. */
export function timeTravel(books: Book[]): { oldest: Book; newest: Book; avg: number } | null {
  const year = firstYear;
  const dated = liked(books)
    .filter((b) => year(b) > 0)
    .sort((a, b) => year(a) - year(b));
  if (dated.length < 3) return null;
  return { oldest: dated[0], newest: dated[dated.length - 1], avg: Math.round(dated.reduce((n, b) => n + year(b), 0) / dated.length) };
}

export const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

/** Monat mit den meisten fertigen Büchern. Braucht echte Enddaten: ab 3 solchen Büchern und 2 im besten Monat. */
export function bestMonth(books: Book[]): { month: string; books: Book[] } | null {
  const done = liked(books).filter((b) => b.finished && b.finished.length > 10);
  if (done.length < 3) return null;
  const top = groups(done, (b) => (b.finished as string).slice(5, 7))[0];
  return top.books.length >= 2 ? { month: MONTHS[Number(top.key) - 1], books: top.books } : null;
}

/** Wahl fürs Buch des Jahres: die beste vergebene Stufe, mindestens 3 Sterne. Bei nur einem Kandidaten gibt es nichts zu wählen. */
export function crownChoices(books: Book[]): Book[] {
  const best = Math.max(3, ...books.map((b) => b.rating ?? 0));
  return books.filter((b) => b.rating === best);
}

/** Spalten der Krönungs-Seite: nie mehr Reihen als Spalten, so passen alle Cover ohne Scrollen auf die Karte. */
export const crownCols = (n: number) => Math.max(3, Math.ceil(Math.sqrt(n)));

/** Buch des Jahres: gekrönt, sonst der einzige Kandidat. */
export function yearKing(books: Book[]): Book | undefined {
  const choices = crownChoices(books);
  return books.find((b) => b.crown) ?? (choices.length === 1 ? choices[0] : undefined);
}

const STATUS_TEXT: Record<Book["status"], string> = { merk: "Merkliste", lese: "Lese ich", gelesen: "Gelesen" };

/** Nach Seite; Einträge ohne Seite ans Ende, dort und bei gleicher Seite nach Datum. */
export const sortNotes = (notes: BookNote[]) => [...notes].sort((a, b) => (a.page ?? 1e5) - (b.page ?? 1e5) || a.added.localeCompare(b.added));

/** Alle Bücher als CSV für Excel (Semikolon, BOM). Zellen mit = + - @ am Anfang bekommen ' davor (keine Formeln). */
export function booksCsv(books: Book[], notes: BookNote[] = []): string {
  const head = ["Titel", "Autor", "Status", "Sterne", "Lesejahr", "Begonnen", "Beendet", "Tage", "Seiten", "Genre", "Buch des Jahres", "Erschienen", "Früher gelesen", "Notizen und Zitate"];
  const cell = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
    return /[";\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
  };
  const rows = books.map((b) => [
    b.title,
    b.author,
    b.status === "gelesen" && b.rating === 0 ? "Abgebrochen" : STATUS_TEXT[b.status],
    b.rating || "",
    b.year,
    b.started?.slice(0, 10),
    b.finished?.slice(0, 10),
    b.days,
    b.pages,
    b.genre,
    b.crown ? "ja" : "",
    b.published,
    (b.reads ?? []).map((r) => r.year ?? "?").join(", "),
    sortNotes(notes.filter((n) => n.bookId === b.id))
      .map((n) => `${n.page ? `S. ${n.page}: ` : ""}${n.quote ? `„${n.text}“` : n.text}`)
      .join("\n"),
  ]);
  return "\uFEFF" + [head, ...rows].map((r) => r.map(cell).join(";")).join("\r\n") + "\r\n";
}

const plain = (t: string) => t.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Vorschläge beim Tippen: Titel der Werke, dazu Autor:innen, deren Name ein Suchwort enthält. */
export function suggestions(hits: BookHit[], query: string): { text: string; author?: string; kind: "titel" | "autor" }[] {
  const words = plain(query).split(/\s+/).filter((w) => w.length >= 3);
  // „J. K. Rowling“ und „J.K. Rowling“ sind dieselbe Person: ohne Punkte und Leerzeichen vergleichen, erste Schreibweise bleibt
  const seen = new Set<string>();
  const authors = hits
    .flatMap((h) => h.author.split(", "))
    .filter((a) => words.some((w) => plain(a).includes(w)))
    .filter((a) => {
      const key = plain(a).replace(/[^a-z0-9]/g, "");
      return !seen.has(key) && !!seen.add(key);
    });
  return [
    ...authors.map((a) => ({ text: a, kind: "autor" as const })),
    ...hits.map((h) => ({ text: h.title, author: h.author, kind: "titel" as const })),
  ].slice(0, 8);
}
