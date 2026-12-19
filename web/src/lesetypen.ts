import { readHours } from "./buecher";
import type { Book } from "./types";

/** Lesetyp des Jahres: Nummer (Bild /lesetypen/NN.webp) und Name. */
export interface Lesetyp {
  nr: number;
  name: string;
}

interface Rule {
  nr: number;
  name: string;
  /** Stärke: ab 1 passt der Typ (Wert ÷ Schwelle). */
  test: (s: Stats) => number;
}

interface Stats {
  books: Book[];
  /** Bücher pro Jahr im Schnitt (Lebenswerk: geteilt durch die Lesejahre) */
  perYear: number;
  share: (...genres: string[]) => number;
  genres: number;
  topShare: number;
  avgPages: number | null;
  avgDays: number | null;
  /** Re-Reads pro Jahr und Anteil Re-Reads an allen Lesungen */
  againPerYear: number;
  againShare: number;
  /** Anteil Autorinnen / Autoren an den Büchern mit bekanntem Geschlecht (unter 5 bekannten: 0) */
  women: number;
  men: number;
  countries: number;
  topCountry: number;
  inSeries: number;
  topSeries: number;
  /** Anzahl verschiedener Reihen */
  seriesCount: number;
}

const genreRule = (nr: number, name: string, min: number, ...genres: string[]): Rule => ({ nr, name, test: (s) => s.share(...genres) / min });

// Stärke ist bei 2 gedeckelt, damit ein Extremwert nicht alles überstimmt. Bei Gleichstand gilt die Reihenfolge.
const RULES: Rule[] = [
  {
    nr: 17,
    name: "Lore Obsessed",
    test: (s) => {
      const share = s.share("Fantasy", "Romantasy", "Science-Fiction", "Dystopie");
      return s.avgPages ? Math.min(share / 0.5, s.avgPages / 500) : 0;
    },
  },
  {
    nr: 12,
    name: "Refusing to Move On",
    test: (s) => Math.max(s.againPerYear / 2, s.againShare / 0.2),
  },
  genreRule(1, "Delulu in a Fantasy World", 0.4, "Fantasy", "Romantasy"),
  genreRule(2, "Avoiding Earth's Plotlines", 0.4, "Science-Fiction"),
  genreRule(19, "Prepper", 0.4, "Dystopie"),
  genreRule(20, "Cowboy Core", 0.3, "Western"),
  genreRule(21, "Healing My Inner Child", 0.4, "Kinderbuch"),
  genreRule(22, "Comic Relief", 0.4, "Graphic Novel"),
  genreRule(3, "Hopeless Romantic", 0.4, "Liebesroman", "Romantasy"),
  genreRule(4, "Crime Junkie", 0.4, "Krimi & Thriller"),
  genreRule(5, "Little Miss Nightmare", 0.3, "Horror"),
  genreRule(6, "Classic Lit Snob", 0.3, "Klassiker"),
  genreRule(7, "Nerd Alert", 0.5, "Sachbuch & Ratgeber", "Biografie & Memoir"),
  { nr: 8, name: "Girls' Girl", test: (s) => s.women / 0.75 },
  { nr: 18, name: "The Male Gaze", test: (s) => s.men / 0.75 },
  {
    nr: 9,
    name: "Citizen of the World",
    // mind. 12 Bücher mit bekanntem Land, mind. 8 Länder außer Deutschland, kein Land über 40 %
    test: (s) => s.countries ? Math.min(s.countries / 8, 0.4 / s.topCountry) : 0,
  },
  {
    nr: 13,
    name: "Commitment Issues? Never.",
    // mind. 50 % in Reihen und mind. 3 Reihen, oder eine Reihe mit mind. 5 Bänden
    test: (s) => Math.max(s.seriesCount >= 3 ? s.inSeries / 0.5 : 0, s.topSeries / 5),
  },
  { nr: 15, name: "Chunky Book Champion", test: (s) => (s.avgPages ?? 0) / 450 },
  { nr: 16, name: "Short King / Queen", test: (s) => s.avgPages ? 220 / s.avgPages : 0 },
  { nr: 10, name: "Bookworm on Steroids", test: (s) => s.perYear / 30 },
  {
    nr: 11,
    name: "No Rush, Just Vibes",
    test: (s) => s.perYear <= 8 && s.avgDays ? s.avgDays / 30 : 0,
  },
  {
    nr: 14,
    name: "Genre-Fluid",
    test: (s) => Math.min(s.genres / 6, 0.3 / (s.topShare || 1)),
  },
];

// Vorrang nach Gruppe: Spezielle Typen, Genres, Autor:innen und Welt, Reihen, Menge und Seiten. Nur innerhalb einer Gruppe gewinnt die Stärke.
const TIERS = [[17, 12], [1, 2, 19, 20, 21, 22, 3, 4, 5, 6, 7], [8, 18], [13], [9], [15, 16, 10, 11, 14]];
const tier = (nr: number) => TIERS.findIndex((t) => t.includes(nr));
const MIN_BOOKS = 5;

const tally = (xs: string[]) => {
  const m = new Map<string, number>();
  for (const x of xs) m.set(x, (m.get(x) ?? 0) + 1);
  return m;
};

/** Autor:innen und Reihen; Anteile nur aus Büchern mit bekanntem Wert, unter 5 bekannten zählt nichts. */
function people(books: Book[]) {
  const sexes = books.flatMap((b) => (b.authorGender ? [b.authorGender] : []));
  const lands = tally(books.flatMap((b) => (b.authorCountry ? [b.authorCountry] : [])));
  const series = tally(books.flatMap((b) => (b.series ? [b.series] : [])));
  const known = (n: number) => (n >= MIN_BOOKS ? n : Infinity);
  const landsKnown = [...lands.values()].reduce((a, b) => a + b, 0);
  const abroad = [...lands.keys()].filter((c) => c !== "DE").length;
  return {
    women: sexes.filter((x) => x === "w").length / known(sexes.length),
    men: sexes.filter((x) => x === "m").length / known(sexes.length),
    countries: landsKnown >= 12 ? abroad : 0,
    topCountry: Math.max(0, ...lands.values()) / (landsKnown || 1),
    inSeries: books.filter((b) => b.series).length / books.length,
    topSeries: Math.max(0, ...series.values()),
    seriesCount: series.size,
  };
}

const avg = (xs: number[]) => (xs.length >= MIN_BOOKS ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : null);

/** Ein Typ für die Lesungen eines Jahres (life: Lebenswerk, Mengen je Lesejahr); unter 5 gelesenen Büchern keiner. Es zählen nur Typen mit Stärke ab 1; Gruppen-Vorrang siehe TIERS, passt nichts, ist es Genre-Fluid. */
export function lesetyp(readings: Book[], life = false): Lesetyp | null {
  // Lebenswerk hat je Buch nur die letzte Lesung: dort zählt ein Re-Read als Buch und als Re-Read
  const rated = readings.filter((b) => (b.rating ?? 0) > 0);
  const books = life ? rated : rated.filter((b) => (b.n ?? 1) === 1);
  if (books.length < MIN_BOOKS) return null;
  const again = rated.filter((b) => (b.n ?? 1) > 1).length;
  // Mengen-Typen (Bookworm, No Rush, Re-Reads) im Lebenswerk je Lesejahr im Schnitt
  const years = life ? new Set(books.map((b) => b.year)).size : 1;
  const counts = new Map<string, number>();
  for (const b of books) if (b.genre) counts.set(b.genre, (counts.get(b.genre) ?? 0) + 1);
  const s: Stats = {
    books,
    perYear: books.length / years,
    share: (...genres) => genres.reduce((n, g) => n + (counts.get(g) ?? 0), 0) / books.length,
    genres: counts.size,
    topShare: Math.max(0, ...counts.values()) / books.length,
    avgPages: avg(books.flatMap((b) => (b.pages ? [b.pages] : []))),
    avgDays: avg(books.flatMap((b) => (readHours(b) ? [(readHours(b) as number) / 24] : []))),
    againPerYear: again / years,
    againShare: again / (life ? books.length : books.length + again),
    ...people(books),
  };
  let best: { r: Rule; strength: number } | null = null;
  for (const r of RULES) {
    const strength = Math.min(r.test(s), 2);
    if (strength < 1) continue;
    if (!best || tier(r.nr) < tier(best.r.nr) || (tier(r.nr) === tier(best.r.nr) && strength > best.strength)) best = { r, strength };
  }
  // Nichts passt: Genre-Fluid statt zufälligem Gewinner
  return best ? { nr: best.r.nr, name: best.r.name } : { nr: 14, name: "Genre-Fluid" };
}

export const lesetypBild = (nr: number) => `/lesetypen/${String(nr).padStart(2, "0")}.webp`;

/** Kurzer Spruch je Typ, warum man ihn hat (Davids Auswahl 19.12.). */
const SPRUCH: Record<number, string> = {
  1: "Fast nur Fantasy. Delulu is the solulu.",
  2: "Fast nur Sci-Fi. Die Erde war dir zu öde.",
  3: "Fast nur Romance. Slow burn, Herz voll.",
  4: "Fast nur Krimis. Verdächtig viel Mord.",
  5: "Viel Horror. Licht im Flur bleibt an.",
  6: "Viele Klassiker. Very Dark Academia.",
  7: "Fast nur Sachbücher. Fun Facts incoming.",
  8: "Frauen haben dein Jahr geschrieben.",
  9: "Bücher aus aller Welt. Weltreise im Sessel.",
  10: "Richtig viele Bücher. Du inhalierst.",
  11: "Langsam gelesen, dafür richtig.",
  12: "Alte Lieblinge, neues Glück.",
  13: "Viele Reihen. Ein Band reicht nie.",
  14: "Quer durch alle Genres. Keine Schublade.",
  15: "Dicke Bücher. Lesen ist Armtraining.",
  16: "Kurze Bücher. Kein Filler, nur Plot.",
  17: "Viel Fantasy, viele Seiten, viel Lore.",
  18: "Viele Autoren. Mal eine Autorin? Nur so.",
  19: "Viel Dystopie. Apokalypse? Vorbereitet.",
  20: "Viele Western. Yeehaw.",
  21: "Kinderbücher statt Erwachsensein.",
  22: "Viele Graphic Novels. Ein Panel sagt alles.",
};

export const lesetypSpruch = (nr: number, life = false) => (life && nr === 8 ? "Frauen haben dein Regal geschrieben." : (SPRUCH[nr] ?? ""));
