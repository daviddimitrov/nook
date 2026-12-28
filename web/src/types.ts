/** Bücher (`buecher.py`): rating 1 bis 5 Sterne, 0 = abgebrochen. */
export interface BookHit {
  googleId: string;
  title: string;
  author: string;
  published?: string | null;
  cover?: string | null;
  genre?: string | null;
  pages?: number | null;
  blurb?: string | null;
}

/** Ein Rücken im Regal-Stapel (`regal.py`); hit fehlt, wenn nichts gefunden wurde, have = steht schon in der Liste */
export interface RegalItem {
  id: string;
  title: string;
  author: string;
  hit?: BookHit;
  have: boolean;
  status?: "gelesen" | "lese" | "merk" | "nein";
  rating?: number;
  /** 0 = Lesejahr unbekannt */
  year?: number;
}

/** Von der Foto-Erkennung: vom Rücken gelesener Titel und Autor, gefundenes Buch */
export interface Reading {
  title: string;
  author: string;
  hit: BookHit | null;
}

export interface Book {
  id: string;
  /** Erste Autor:in: w/m und Land (ISO), Buchreihe; für die Lesetypen */
  authorGender?: "w" | "m" | null;
  authorCountry?: string | null;
  series?: string | null;
  title: string;
  author: string;
  cover?: string | null;
  published?: string | null;
  status: "merk" | "lese" | "gelesen";
  rating?: number | null;
  /** Wann zuletzt bewertet, für den Vergleich beim Bewerten */
  ratedAt?: string | null;
  /** Alte 1 bis 3 Herzen, solange das Buch noch keine Sterne hat */
  oldHearts?: number | null;
  year?: number | null;
  started?: string | null;
  finished?: string | null;
  /** Nachtrag ohne Start/Ende: Lesedauer in Tagen */
  days?: number | null;
  /** Jahr der Erstausgabe (Open Library) */
  firstYear?: number | null;
  /** Genre aus GENRES (KI ordnet beim Hinzufügen ein, im Buch-Menü änderbar) */
  genre?: string | null;
  /** Die drei passendsten Genres laut KI, Nische zuerst: Knöpfe im Buch-Menü */
  genres?: string[];
  /** Merklisten-Buch ist erschienen, türkise Blase noch nicht angetippt */
  out?: boolean;
  /** Buch des Jahres, höchstens eins je Lesejahr */
  crown?: boolean;
  /** Zählt nicht zum Geschmack für Empfehlungen */
  recIgnore?: boolean;
  /** Seitenzahl (DNB, sonst Google, sonst Open Library; im Buch-Menü änderbar) */
  pages?: number | null;
  /** Frühere Lesungen, älteste zuerst, ohne eigene Bewertung (eine je Buch); die aktuelle steht in den Feldern oben */
  reads?: BookRead[];
  /** Nur im Regal und Rückblick (readings): wievielte Lesung */
  n?: number;
}

export interface BookNote {
  id: string;
  bookId: string;
  quote: boolean;
  text: string;
  page: number | null;
  /** Angelegt am (JJJJ-MM-TT) */
  added: string;
}

export interface BookRead {
  year: number | null;
  started?: string | null;
  finished?: string | null;
  days?: number | null;
  crown?: boolean;
}

/** Freund mit Zahl gemeinsam gelesener Bücher */
export interface Friend {
  id: string;
  name: string;
  avatar: string;
  common: number;
}

export interface Person {
  id: string;
  name: string;
  avatar: string;
}

export interface Friends {
  friends: Friend[];
  incoming: Person[];
  outgoing: Person[];
}

/** Wie ein Freund ein Buch bewertet hat (0 = abgebrochen) */
export interface FriendRating {
  id: string;
  name: string;
  avatar: string;
  rating: number;
}

/** Gemeinsam gelesenes Buch mit meiner und seiner Bewertung */
export interface CommonBook {
  id: string;
  title: string;
  author: string;
  cover?: string | null;
  mine: number;
  theirs: number;
}

/** Vom Freund mit 4 oder 5 Sternen bewertet, bei mir unbekannt */
export interface LovedBook {
  id: string;
  title: string;
  author: string;
  cover?: string | null;
  published?: string | null;
  genre?: string | null;
  pages?: number | null;
  rating: number;
}

export type ShareKind = "lese" | "bewertet" | "merk" | "herz";

/** Geteiltes Buch an mich: schwebt als pinke Blase auf der Startseite */
export interface Share {
  id: string;
  from: string;
  name: string;
  avatar: string;
  kind: ShareKind;
  bookId: string;
  book: { title: string; author?: string; cover?: string; published?: string; genre?: string };
  rating: number | null;
  at: string;
}

/** Für den Rückblick: Bücher eines Freunds im Jahr. Nicht gemeinsam gelesene ohne Titel (nur Sterne und Seiten). */
export interface Partner {
  name: string;
  avatar?: string;
  books: { id: string; title: string; author: string; cover: string | null; rating: number; pages: number | null }[];
}

/** Empfehlung (einmal im Monat neu berechnet) */
export interface Rec {
  id: string;
  title: string;
  author: string;
  cover?: string | null;
  published?: string | null;
  genre?: string | null;
  blurb: string;
  reason: string;
  new: boolean;
  /** Erscheinungstag „2027-01-15“ oder -monat „2027-01“ */
  release?: string | null;
  status?: "bald" | "brandneu" | "neu" | null;
  /** Score-Band 1 (Mal was anderes) bis 5 (Volltreffer) */
  band: number;
  /** Grund in einer Zeile (Laserschrift) */
  head: string;
  /** Gründe als Säulen, Stärke 1–5; Freund:innen mit Namen und Sternen (fehlen in Listen vor dem 28.12.) */
  bars: { label: string; level: number; stars?: number; friend: boolean; avatar?: string }[];
}

/** Monitoring für den Admin. Zeiten in UTC ohne Zone, errors null: CloudWatch antwortet nicht. */
export interface MonitoringStatus {
  users: number;
  active: number;
  approvals: number;
  usd: number;
  maxUsd: number;
  last: { name: string; at: string; count: number } | null;
  next: { name: string; at: string } | null;
  failed: { name: string; at: string; error: string }[];
  errors: number | null;
}

/** Letzter Empfehlungs-Lauf (Admin-Seite). */
export interface RecsRun {
  at: string | null;
  error: string | null;
  stats: {
    count?: number;
    picks?: number;
    model?: string;
    usd?: number;
    tokens_in?: number;
    tokens_out?: number;
    not_found?: number;
    known?: number;
    no_cover?: number;
    no_blurb?: number;
    later?: number;
  };
}

/** Genres für Empfehlungen: love = Lieblingsgenre, no = nie empfehlen, fehlt = neutral */
export type RecGenres = Record<string, "love" | "no">;
