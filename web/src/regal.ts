import type { RegalItem } from "./types";

/** Nächster offener Rücken ab `from` (ohne Entscheidung, nicht „schon da“), sonst -1. */
export function nextOpen(items: RegalItem[], from = 0): number {
  return items.findIndex((it, i) => i >= from && !it.status && !it.have);
}

export const decided = (items: RegalItem[]) => items.filter((i) => i.status || i.have).length;

/** Zahl der Bücher, die beim Fertig neu in die Liste kommen. */
export const toImport = (items: RegalItem[]) => items.filter((i) => i.hit && !i.have && i.status && i.status !== "nein").length;
