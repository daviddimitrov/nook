import type { Box, RegalItem } from "./types";

/** Nächster offener Rücken ab `from` (ohne Entscheidung, nicht „schon da“), sonst -1. */
export function nextOpen(items: RegalItem[], from = 0): number {
  return items.findIndex((it, i) => i >= from && !it.status && !it.have);
}

export const decided = (items: RegalItem[]) => items.filter((i) => i.status || i.have).length;

/** Zahl der Bücher, die beim Fertig neu in die Liste kommen. */
export const toImport = (items: RegalItem[]) => items.filter((i) => i.hit && !i.have && i.status && i.status !== "nein").length;

/** Pixelrechteck eines Rückens mit Luft (pad je Seite, Standard 8 %), begrenzt auf das Foto. */
export function padRect(b: Box, width: number, height: number, pad = 0.08) {
  const w = ((b.x1 - b.x0) / 100) * width;
  const h = ((b.y1 - b.y0) / 100) * height;
  const left = Math.max(0, (b.x0 / 100) * width - w * pad);
  const top = Math.max(0, (b.y0 / 100) * height - h * pad);
  const right = Math.min(width, (b.x1 / 100) * width + w * pad);
  const bottom = Math.min(height, (b.y1 / 100) * height + h * pad);
  return { sx: left, sy: top, sw: right - left, sh: bottom - top };
}

/** Ausschnitt drehen (Grad im Uhrzeigersinn) und auf höchstens `max` Pixel Kantenlänge verkleinern. */
export function renderCrop(src: CanvasImageSource, r: ReturnType<typeof padRect>, turn: number, max = 480): HTMLCanvasElement {
  const k = Math.min(1, max / Math.max(r.sw, r.sh));
  const sideways = turn === 90 || turn === 270;
  const out = document.createElement("canvas");
  out.width = Math.max(1, Math.round((sideways ? r.sh : r.sw) * k));
  out.height = Math.max(1, Math.round((sideways ? r.sw : r.sh) * k));
  const ctx = out.getContext("2d");
  if (!ctx) return out;
  ctx.translate(out.width / 2, out.height / 2);
  ctx.rotate((turn * Math.PI) / 180);
  ctx.scale(k, k);
  ctx.drawImage(src, r.sx, r.sy, r.sw, r.sh, -r.sw / 2, -r.sh / 2, r.sw, r.sh);
  return out;
}
