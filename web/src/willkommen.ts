/** Willkommens-Interview für neue Konten: Logik ohne React. */

import type { BookHit } from "./types";

/** Raster wächst per Knopf in diesen Schritten, mehr gibt es nicht. */
export const STEPS = [30, 60, 99];
export const nextStep = (shown: number) => STEPS.find((s) => s > shown) ?? null;

/** Was man gerade liest oder schon im Raster hat, fliegt raus (gleiche ID oder gleicher Titel). */
export function fresh(hits: BookHit[], skip: BookHit[]): BookHit[] {
  const ids = new Set(skip.map((h) => h.googleId));
  const titles = new Set(skip.map((h) => h.title.toLowerCase()));
  return hits.filter((h) => !ids.has(h.googleId) && !titles.has(h.title.toLowerCase()) && (ids.add(h.googleId), titles.add(h.title.toLowerCase())));
}

const FLAG = "purl.willkommen";
/** Nur direkt nach dem Registrieren gesetzt. shortcut: gilt je Gerät, reicht weil man sich dort registriert. */
export const welcomeOpen = () => localStorage.getItem(FLAG) === "1";
export const openWelcome = () => localStorage.setItem(FLAG, "1");
export const closeWelcome = () => localStorage.removeItem(FLAG);
/** Demo-Seite mit neuen Funktionen, nur für dieses Testkonto */
export const DEMO_USER = "moonboy";
