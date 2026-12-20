/** Willkommens-Interview für neue Konten: Fragenbaum und Punkte-Logik ohne React. */

import { FALLBACK_GENRES, GENRES } from "./buecher";

type Points = Partial<Record<(typeof GENRES)[number], number>>;
export interface Option {
  text: string;
  icon: string;
  pts?: Points;
  /** Ast: diese Folgefrage kommt direkt danach */
  next?: string;
}
export interface Question {
  id: string;
  title: string;
  options: Option[];
  /** Mehrfachauswahl mit Weiter-Knopf */
  multi?: boolean;
  /** Dies oder das: zwei Hälften */
  pair?: boolean;
}

const KT = "Krimi & Thriller";
const SF = "Science-Fiction";
const HR = "Historischer Roman";
const GR = "Gegenwartsroman";
const BM = "Biografie & Memoir";
const SR = "Sachbuch & Ratgeber";
const GN = "Graphic Novel";

export const QUESTIONS: Question[] = [
  // Wer bist du (ohne Punkte)
  { id: "menge", title: "Wie viel liest du?", options: [
    { text: "Kaum, will mehr", icon: "bi-hourglass" },
    { text: "Ein paar im Jahr", icon: "bi-calendar3" },
    { text: "Eins im Monat", icon: "bi-calendar-check" },
    { text: "Ständig", icon: "bi-infinity" },
  ] },
  { id: "form", title: "Wie liest du?", multi: true, options: [
    { text: "Papier", icon: "bi-book" },
    { text: "E-Book", icon: "bi-tablet" },
    { text: "Hörbuch", icon: "bi-headphones" },
  ] },
  { id: "wann", title: "Wann liest du am liebsten?", options: [
    { text: "Abends im Bett", icon: "bi-moon-stars" },
    { text: "Unterwegs", icon: "bi-train-front" },
    { text: "Im Urlaub am Stück", icon: "bi-sun" },
    { text: "Immer zwischendurch", icon: "bi-shuffle" },
  ] },
  // Vorlieben
  { id: "wozu", title: "Ein gutes Buch soll mich …", options: [
    { text: "abschalten lassen", icon: "bi-cup-hot", pts: { Liebesroman: 1, Fantasy: 1 }, next: "abschalten" },
    { text: "mitreißen", icon: "bi-lightning-charge", pts: { [KT]: 1, Fantasy: 1, Dystopie: 1 }, next: "mitreissen" },
    { text: "berühren", icon: "bi-heart", pts: { [GR]: 1, Liebesroman: 1 }, next: "beruehren" },
    { text: "schlauer machen", icon: "bi-lightbulb", pts: { [SR]: 2, [BM]: 1 }, next: "wissen" },
  ] },
  { id: "abschalten", title: "Was entspannt dich am meisten?", options: [
    { text: "Happy End garantiert", icon: "bi-emoji-smile", pts: { Liebesroman: 3, Romantasy: 1 } },
    { text: "Etwas zum Lachen", icon: "bi-emoji-laughing", pts: { [GR]: 1, [GN]: 2, Kinderbuch: 1 } },
    { text: "Abenteuer in einer anderen Welt", icon: "bi-compass", pts: { Fantasy: 3, Kinderbuch: 1 } },
    { text: "Gemütlich rätseln, wer's war", icon: "bi-search", pts: { [KT]: 3 } },
  ] },
  { id: "mitreissen", title: "Was hält dich nachts wach?", options: [
    { text: "Wer ist der Täter?", icon: "bi-fingerprint", pts: { [KT]: 3 } },
    { text: "Überleben in einer kaputten Welt", icon: "bi-radioactive", pts: { Dystopie: 3, [SF]: 1 } },
    { text: "Magie und große Schlachten", icon: "bi-stars", pts: { Fantasy: 3, Romantasy: 1 } },
    { text: "Angst im Nacken", icon: "bi-eye", pts: { Horror: 3 } },
  ] },
  { id: "beruehren", title: "Was trifft dich am meisten?", options: [
    { text: "Die große Liebe", icon: "bi-hearts", pts: { Liebesroman: 3, Romantasy: 1 } },
    { text: "Familie und Freundschaft", icon: "bi-people", pts: { [GR]: 3 } },
    { text: "Schicksale aus früheren Zeiten", icon: "bi-hourglass-split", pts: { [HR]: 3 } },
    { text: "Erwachsen werden", icon: "bi-backpack", pts: { Jugendbuch: 3 } },
  ] },
  { id: "wissen", title: "Worüber willst du mehr wissen?", options: [
    { text: "Menschen und ihre Leben", icon: "bi-person-vcard", pts: { [BM]: 3 } },
    { text: "Wie wir und die Gesellschaft ticken", icon: "bi-diagram-3", pts: { [SR]: 3 } },
    { text: "Geschichte", icon: "bi-bank", pts: { [SR]: 2, [HR]: 1 } },
    { text: "Zukunft und Technik", icon: "bi-cpu", pts: { [SR]: 1, [SF]: 2 } },
  ] },
  { id: "sog", title: "Was zieht dich in ein Buch?", options: [
    { text: "Ein Plot, der rast", icon: "bi-speedometer2", pts: { [KT]: 2, Dystopie: 1, Horror: 1 } },
    { text: "Figuren, die mir nahegehen", icon: "bi-person-heart", pts: { [GR]: 2, Liebesroman: 1, [BM]: 1 } },
    { text: "Eine Welt zum Verschwinden", icon: "bi-globe2", pts: { Fantasy: 1, Romantasy: 1 }, next: "welt" },
    { text: "Eine Idee, die nicht loslässt", icon: "bi-lightbulb", pts: { [SF]: 2, Dystopie: 1, Klassiker: 1, [SR]: 1 } },
  ] },
  { id: "welt", title: "Welche Welt?", options: [
    { text: "Magie und Drachen", icon: "bi-fire", pts: { Fantasy: 3 } },
    { text: "Magie mit Romantik", icon: "bi-suit-heart", pts: { Romantasy: 3 } },
    { text: "Sterne und Raumschiffe", icon: "bi-rocket-takeoff", pts: { [SF]: 3 } },
    { text: "Echte Orte, frühere Zeit", icon: "bi-map", pts: { [HR]: 2, Western: 1 } },
  ] },
  { id: "reise", title: "Wohin willst du reisen?", options: [
    { text: "In andere Welten", icon: "bi-moon-stars", pts: { Fantasy: 2, Romantasy: 1 } },
    { text: "In die Vergangenheit", icon: "bi-hourglass-bottom", pts: { [HR]: 1 }, next: "zeit" },
    { text: "In die Zukunft", icon: "bi-rocket", pts: { [SF]: 1 }, next: "zukunft" },
    { text: "Ins echte Leben von heute", icon: "bi-cup-straw", pts: { [GR]: 2, [KT]: 1 } },
  ] },
  { id: "zeit", title: "Welche Zeit?", options: [
    { text: "Mittelalter", icon: "bi-shield", pts: { [HR]: 3 } },
    { text: "Wilder Westen", icon: "bi-sunset", pts: { Western: 3 } },
    { text: "Salons und Bälle", icon: "bi-feather", pts: { Klassiker: 2, Liebesroman: 1 } },
    { text: "Das 20. Jahrhundert", icon: "bi-broadcast", pts: { [HR]: 2, [BM]: 1 } },
  ] },
  { id: "zukunft", title: "Wie sieht die Zukunft aus?", options: [
    { text: "Weit draußen im All", icon: "bi-rocket-takeoff", pts: { [SF]: 3 } },
    { text: "Düster, alles überwacht", icon: "bi-camera-video", pts: { Dystopie: 3 } },
    { text: "Voller KI und Technik", icon: "bi-robot", pts: { [SF]: 2, [SR]: 1 } },
    { text: "Nach dem Ende der Welt", icon: "bi-cloud-lightning", pts: { Dystopie: 2, Horror: 1 } },
  ] },
  { id: "spannung", title: "Wie viel Spannung?", options: [
    { text: "Herzrasen", icon: "bi-activity", pts: { [KT]: 2, Horror: 1, Dystopie: 1 } },
    { text: "Gemütliches Rätseln", icon: "bi-puzzle", pts: { [KT]: 2, Kinderbuch: 1 } },
    { text: "Darf ruhig leise sein", icon: "bi-feather", pts: { [GR]: 2, Klassiker: 1, [BM]: 1 } },
  ] },
  { id: "grusel", title: "Gruseln?", options: [
    { text: "Unbedingt", icon: "bi-emoji-dizzy", pts: { Horror: 2 }, next: "gruselart" },
    { text: "Ein bisschen Gänsehaut", icon: "bi-wind", pts: { Horror: 1, [KT]: 1 } },
    { text: "Bloß nicht", icon: "bi-x-octagon", pts: { Horror: -5 } },
  ] },
  { id: "gruselart", title: "Welcher Grusel?", options: [
    { text: "Geister und Flüche", icon: "bi-moon", pts: { Horror: 2, Fantasy: 1 } },
    { text: "Psycho im Kopf", icon: "bi-person-bounding-box", pts: { [KT]: 2, Horror: 1 } },
    { text: "Alter Schauer-Klassiker", icon: "bi-book-half", pts: { Klassiker: 2, Horror: 1 } },
    { text: "Monster", icon: "bi-bug", pts: { Horror: 3 } },
  ] },
  { id: "gefuehl", title: "Wie viel Gefühl?", options: [
    { text: "Taschentücher bereit", icon: "bi-droplet", pts: { [GR]: 2, Jugendbuch: 1, [HR]: 1 } },
    { text: "Herzklopfen und Romantik", icon: "bi-heart-pulse", pts: { Liebesroman: 1, Romantasy: 1 }, next: "romantik" },
    { text: "Lieber nüchtern", icon: "bi-thermometer-snow", pts: { [SR]: 1, [KT]: 1, [SF]: 1, Liebesroman: -2 } },
  ] },
  { id: "romantik", title: "Wie viel Romantik?", options: [
    { text: "Die Liebe ist die Hauptsache", icon: "bi-hearts", pts: { Liebesroman: 3 } },
    { text: "Mit Magie und Gefahr", icon: "bi-magic", pts: { Romantasy: 3 } },
    { text: "Gern spicy", icon: "bi-fire", pts: { Liebesroman: 2, Romantasy: 2 } },
    { text: "Nebenbei reicht", icon: "bi-heart-half", pts: { Fantasy: 1, Jugendbuch: 1 } },
  ] },
  { id: "echt", title: "Echt oder erfunden?", options: [
    { text: "Wahre Geschichten über Menschen", icon: "bi-person-vcard", pts: { [BM]: 3 } },
    { text: "Wie Gesellschaft funktioniert", icon: "bi-diagram-3", pts: { [SR]: 2, [GR]: 1, Dystopie: 1 } },
    { text: "Geschichte und Hintergründe", icon: "bi-bank", pts: { [HR]: 2, [SR]: 1 } },
    { text: "Nur Erfundenes", icon: "bi-stars", pts: { [SR]: -3, [BM]: -3 } },
  ] },
  { id: "kindheit", title: "Liest du Bücher aus deiner Kindheit wieder?", options: [
    { text: "Ja, die sind die besten", icon: "bi-balloon-heart", pts: { Kinderbuch: 3 } },
    { text: "Ab und zu", icon: "bi-arrow-repeat", pts: { Kinderbuch: 1, Jugendbuch: 1 } },
    { text: "Nein", icon: "bi-arrow-right", pts: { Kinderbuch: -2 } },
  ] },
  { id: "p1", title: "Drache oder Detektiv?", pair: true, options: [
    { text: "Drache", icon: "bi-fire", pts: { Fantasy: 2, Romantasy: 1 } },
    { text: "Detektiv", icon: "bi-search", pts: { [KT]: 2 } },
  ] },
  { id: "p2", title: "Liebesbrief oder Lagebericht?", pair: true, options: [
    { text: "Liebesbrief", icon: "bi-envelope-heart", pts: { Liebesroman: 2, Romantasy: 1 } },
    { text: "Lagebericht", icon: "bi-clipboard-data", pts: { [SR]: 2, Dystopie: 1 } },
  ] },
  { id: "p3", title: "Raumschiff oder Postkutsche?", pair: true, options: [
    { text: "Raumschiff", icon: "bi-rocket-takeoff", pts: { [SF]: 2 } },
    { text: "Postkutsche", icon: "bi-sunset", pts: { Western: 2, [HR]: 1, Klassiker: 1 } },
  ] },
  { id: "p4", title: "Bilder oder nur Text?", pair: true, options: [
    { text: "Bilder und Panels", icon: "bi-grid-1x2", pts: { [GN]: 3 } },
    { text: "Nur Text", icon: "bi-text-paragraph", pts: { [GN]: -2 } },
  ] },
];

const BRANCHES = new Set(QUESTIONS.flatMap((q) => q.options.map((o) => o.next).filter(Boolean)));
const byId = new Map(QUESTIONS.map((q) => [q.id, q]));

/** Fragen in der Reihenfolge, wie sie kommen: Stamm, und hinter einer Antwort mit Ast dessen Folgefrage.
 * answers: Frage-ID auf gewählte Antwort-Nummern. Unbeantwortete Äste erscheinen erst, wenn ihre Antwort gewählt ist. */
export function path(answers: Record<string, number[]>): Question[] {
  const out: Question[] = [];
  const walk = (q: Question) => {
    out.push(q);
    for (const i of answers[q.id] ?? []) {
      const next = q.options[i]?.next;
      if (next) walk(byId.get(next) as Question);
    }
  };
  QUESTIONS.filter((q) => !BRANCHES.has(q.id)).forEach(walk);
  return out;
}

/** Punkte je Genre aus allen Antworten auf dem aktuellen Weg (verlassene Äste zählen nicht). */
export function scores(answers: Record<string, number[]>): Record<string, number> {
  const s: Record<string, number> = Object.fromEntries(GENRES.map((g) => [g, 0]));
  for (const q of path(answers)) for (const i of answers[q.id] ?? []) for (const [g, p] of Object.entries(q.options[i]?.pts ?? {})) s[g] += p ?? 0;
  return s;
}

/** Top 3 mit mehr als 0 Punkten. Gleichstand: spezielle Genres vor Sammel-Genres, dann Reihenfolge der Genre-Liste. */
export function topGenres(answers: Record<string, number[]>, n = 3): string[] {
  const s = scores(answers);
  const rank = (g: string) => (FALLBACK_GENRES.includes(g) ? 1 : 0);
  return [...GENRES]
    .filter((g) => s[g] > 0)
    .sort((a, b) => s[b] - s[a] || rank(a) - rank(b) || GENRES.indexOf(a) - GENRES.indexOf(b))
    .slice(0, n);
}

const FLAG = "purl.willkommen";
/** Nur direkt nach dem Registrieren gesetzt. shortcut: gilt je Gerät, reicht weil man sich dort registriert. */
export const welcomeOpen = () => localStorage.getItem(FLAG) === "1";
export const openWelcome = () => localStorage.setItem(FLAG, "1");
export const closeWelcome = () => localStorage.removeItem(FLAG);
