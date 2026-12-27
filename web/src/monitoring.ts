import type { MonitoringStatus } from "./types";
import { utc } from "./Empfehlungen";

const DAY = 86_400_000;

/** „heute, 03:01 Uhr“, „morgen, …“, „gestern, …“, sonst „28.11., …“ (Ortszeit des Geräts). */
export function wann(at: string, now = new Date()): string {
  const d = utc(at);
  const time = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / DAY);
  const day = { "-1": "gestern", "0": "heute", "1": "morgen" }[String(days)] ?? d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });
  return `${day}, ${time} Uhr`;
}

/** Was gerade nicht stimmt, in ganzen Sätzen. Leer: alles läuft. */
export function probleme(s: MonitoringStatus): string[] {
  return [
    ...s.failed.map((f) => `Der Lauf für ${f.name.toUpperCase()} ist fehlgeschlagen.`),
    ...(s.usd >= s.maxUsd ? ["Der Kostendeckel ist erreicht, neue Läufe pausieren."] : []),
    ...(s.errors === null ? ["Die Serverfehler sind nicht abrufbar."] : s.errors ? [`${s.errors} Serverfehler in den letzten 24 Stunden.`] : []),
  ];
}
