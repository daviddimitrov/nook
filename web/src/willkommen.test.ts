import { describe, expect, it } from "vitest";

import { GENRES } from "./buecher";
import { path, QUESTIONS, scores, topGenres } from "./willkommen";

const pick = (title: string) => {
  const q = QUESTIONS.find((x) => x.title === title) ?? QUESTIONS[0];
  return (text: string): [string, number[]] => [q.id, [q.options.findIndex((o) => o.text === text)]];
};

describe("willkommen", () => {
  it("jeder Ast zeigt auf eine Frage, Punkte nur auf echte Genres", () => {
    const ids = new Set(QUESTIONS.map((q) => q.id));
    for (const q of QUESTIONS)
      for (const o of q.options) {
        if (o.next) expect(ids.has(o.next)).toBe(true);
        for (const g of Object.keys(o.pts ?? {})) expect(GENRES).toContain(g);
      }
  });

  it("Äste kommen nur nach ihrer Antwort und zählen nur dann", () => {
    expect(path({}).map((q) => q.id)).not.toContain("zeit");
    const a = Object.fromEntries([pick("Wohin willst du reisen?")("In die Vergangenheit"), pick("Welche Zeit?")("Wilder Westen")]);
    const ids = path(a).map((q) => q.id);
    expect(ids.indexOf("zeit")).toBe(ids.indexOf("reise") + 1);
    expect(scores(a).Western).toBe(3);
    // Antwort gewechselt: der alte Ast und seine Punkte sind weg
    const b = { ...a, ...Object.fromEntries([pick("Wohin willst du reisen?")("In andere Welten")]) };
    expect(path(b).map((q) => q.id)).not.toContain("zeit");
    expect(scores(b).Western).toBe(0);
  });

  it("Top 3 nach Punkten, Minus schließt aus, Sammel-Genre verliert Gleichstand", () => {
    const a = Object.fromEntries([
      pick("Ein gutes Buch soll mich …")("berühren"),
      pick("Was trifft dich am meisten?")("Erwachsen werden"),
      pick("Wohin willst du reisen?")("In die Zukunft"),
      pick("Wie sieht die Zukunft aus?")("Düster, alles überwacht"),
      pick("Gruseln?")("Bloß nicht"),
    ]);
    expect(topGenres(a)).toEqual(["Dystopie", "Jugendbuch", "Science-Fiction"]);
    expect(topGenres(a)).not.toContain("Horror");
    expect(topGenres({})).toEqual([]);
  });
});
