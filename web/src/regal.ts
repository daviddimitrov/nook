import type { RegalItem } from "./types";

/** Pixelrand eines Rückens: Prozent der Bildbreite plus 1 % Luft, begrenzt auf das Bild. */
export function cropBox(x0: number, x1: number, width: number) {
  const left = Math.max(0, Math.floor(((x0 - 1) / 100) * width));
  const right = Math.min(width, Math.ceil(((x1 + 1) / 100) * width));
  return { left, width: Math.max(1, right - left) };
}

/** Nächster offener Rücken ab `from` (ohne Entscheidung, nicht „schon da“), sonst -1. */
export function nextOpen(items: RegalItem[], from = 0): number {
  return items.findIndex((it, i) => i >= from && !it.status && !it.have);
}

export const decided = (items: RegalItem[]) => items.filter((i) => i.status || i.have).length;

/** Zahl der Bücher, die beim Fertig neu in die Liste kommen. */
export const toImport = (items: RegalItem[]) => items.filter((i) => i.hit && !i.have && i.status && i.status !== "nein").length;
