import { readHours } from "./buecher";
import type { Book } from "./types";

/** Lesetyp des Jahres: Nummer (Bild /lesetypen/NN.webp), Name und die Zahl, die ihn ausgelöst hat. */
export interface Lesetyp {
  nr: number;
  name: string;
  value: string;
}

interface Rule {
  nr: number;
  name: string;
  /** Stärke: ab 1 passt der Typ (Wert ÷ Schwelle), dazu der Text zur Zahl. */
  test: (s: Stats) => [number, string];
}

interface Stats {
  books: Book[];
  share: (...genres: string[]) => number;
  genres: number;
  topShare: number;
  avgPages: number | null;
  avgDays: number | null;
  again: number;
  /** Anteil Autorinnen / Autoren an den Büchern mit bekanntem Geschlecht (unter 3 bekannten: 0) */
  women: number;
  men: number;
  countries: number;
  topCountry: number;
  inSeries: number;
  topSeries: number;
}

const pct = (x: number) => `${Math.round(x * 100)} %`;
const genreRule = (nr: number, name: string, min: number, label: string, ...genres: string[]): Rule => ({
  nr,
  name,
  test: (s) => [s.share(...genres) / min, `${pct(s.share(...genres))} ${label}`],
});

// Reihenfolge = Vorrang bei gleicher Stärke: spezielle Typen vor Genres vor Mengen. SPECIAL gewinnen immer, wenn sie passen.
const RULES: Rule[] = [
  {
    nr: 17,
    name: "Lore Obsessed",
    test: (s) => {
      const share = s.share("Fantasy", "Romantasy", "Science-Fiction", "Dystopie");
      return [s.avgPages ? Math.min(share / 0.5, s.avgPages / 500) : 0, `${pct(share)} Fantasy & Sci-Fi, Ø ${s.avgPages ?? 0} Seiten`];
    },
  },
  {
    nr: 12,
    name: "Refusing to Move On",
    test: (s) => [Math.max(s.again / 2, s.again / (s.books.length + s.again) / 0.2), `${s.again}× noch mal gelesen`],
  },
  genreRule(1, "Delulu in a Fantasy World", 0.4, "Fantasy", "Fantasy", "Romantasy"),
  genreRule(2, "Avoiding Earth's Plotlines", 0.4, "Sci-Fi & Dystopie", "Science-Fiction", "Dystopie"),
  genreRule(3, "Hopeless Romantic", 0.4, "Romance", "Liebesroman", "Romantasy"),
  genreRule(4, "Crime Junkie", 0.4, "Krimi & Thriller", "Krimi & Thriller"),
  genreRule(5, "Little Miss Nightmare", 0.3, "Horror", "Horror"),
  genreRule(6, "Classic Lit Snob", 0.3, "Klassiker", "Klassiker"),
  genreRule(7, "Nerd Alert", 0.5, "Sachbücher", "Sachbuch & Ratgeber", "Biografie & Memoir"),
  { nr: 8, name: "Girls' Girl", test: (s) => [s.women / 0.75, `${pct(s.women)} Autorinnen`] },
  { nr: 18, name: "The Male Gaze", test: (s) => [s.men / 0.75, `${pct(s.men)} Autoren`] },
  {
    nr: 9,
    name: "Citizen of the World",
    test: (s) => [s.countries ? Math.min(s.countries / 5, 0.5 / s.topCountry) : 0, `Autor:innen aus ${s.countries} Ländern`],
  },
  {
    nr: 13,
    name: "Commitment Issues? Never.",
    test: (s) => [Math.max(s.inSeries / 0.4, s.topSeries / 3), `${pct(s.inSeries)} aus Buchreihen`],
  },
  { nr: 15, name: "Chunky Book Champion", test: (s) => [(s.avgPages ?? 0) / 450, `Ø ${s.avgPages ?? 0} Seiten`] },
  { nr: 16, name: "Short King / Queen", test: (s) => [s.avgPages ? 220 / s.avgPages : 0, `Ø ${s.avgPages ?? 0} Seiten`] },
  { nr: 10, name: "Bookworm on Steroids", test: (s) => [s.books.length / 30, `${s.books.length} Bücher`] },
  {
    nr: 11,
    name: "No Rush, Just Vibes",
    test: (s) => [s.books.length <= 8 && s.avgDays ? s.avgDays / 30 : 0, `Ø ${s.avgDays ?? 0} Tage pro Buch`],
  },
  {
    nr: 14,
    name: "Genre-Fluid",
    test: (s) => [Math.min(s.genres / 6, 0.3 / (s.topShare || 1)), `${s.genres} Genres`],
  },
];

const SPECIAL = new Set([17, 12]);

const tally = (xs: string[]) => {
  const m = new Map<string, number>();
  for (const x of xs) m.set(x, (m.get(x) ?? 0) + 1);
  return m;
};

/** Autor:innen und Reihen; Anteile nur aus Büchern mit bekanntem Wert, unter 3 bekannten zählt nichts. */
function people(books: Book[]) {
  const sexes = books.flatMap((b) => (b.authorGender ? [b.authorGender] : []));
  const lands = tally(books.flatMap((b) => (b.authorCountry ? [b.authorCountry] : [])));
  const series = tally(books.flatMap((b) => (b.series ? [b.series] : [])));
  const known = (n: number) => (n >= 3 ? n : Infinity);
  const landsKnown = [...lands.values()].reduce((a, b) => a + b, 0);
  return {
    women: sexes.filter((x) => x === "w").length / known(sexes.length),
    men: sexes.filter((x) => x === "m").length / known(sexes.length),
    countries: landsKnown >= 3 ? lands.size : 0,
    topCountry: Math.max(0, ...lands.values()) / (landsKnown || 1),
    inSeries: books.filter((b) => b.series).length / books.length,
    topSeries: Math.max(0, ...series.values()),
  };
}

const avg = (xs: number[]) => (xs.length >= 3 ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : null);

/** Ein Typ für die Lesungen eines Jahres; unter 3 gelesenen Büchern keiner. Lore Obsessed und Refusing to Move On gehen vor, sonst gewinnt der stärkste (auch wenn keiner ganz passt). */
export function lesetyp(readings: Book[]): Lesetyp | null {
  const books = readings.filter((b) => (b.rating ?? 0) > 0 && (b.n ?? 1) === 1);
  if (books.length < 3) return null;
  const counts = new Map<string, number>();
  for (const b of books) if (b.genre) counts.set(b.genre, (counts.get(b.genre) ?? 0) + 1);
  const s: Stats = {
    books,
    share: (...genres) => genres.reduce((n, g) => n + (counts.get(g) ?? 0), 0) / books.length,
    genres: counts.size,
    topShare: Math.max(0, ...counts.values()) / books.length,
    avgPages: avg(books.flatMap((b) => (b.pages ? [b.pages] : []))),
    avgDays: avg(books.flatMap((b) => (readHours(b) ? [(readHours(b) as number) / 24] : []))),
    again: readings.filter((b) => (b.rating ?? 0) > 0 && (b.n ?? 1) > 1).length,
    ...people(books),
  };
  let best: { r: Rule; strength: number; value: string } | null = null;
  for (const r of RULES) {
    const [strength, value] = r.test(s);
    const special = SPECIAL.has(r.nr) && strength >= 1;
    if (special) return { nr: r.nr, name: r.name, value };
    if (!best || strength > best.strength) best = { r, strength, value };
  }
  return best && { nr: best.r.nr, name: best.r.name, value: best.value };
}

export const lesetypBild = (nr: number) => `/lesetypen/${String(nr).padStart(2, "0")}.webp`;
