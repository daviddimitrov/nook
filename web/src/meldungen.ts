/** Rückmeldungen der App: Laserschrift (notify) und Bestätigungs-Pop-up (ask). Anzeige in Meldungen.tsx. */
export type Tone = "t" | "p" | "e"; // t = eigene Bücher (türkis), p = Freunde (pink), e = Fehler
export interface Note { id: number; text: string; tone: Tone }
export interface Question { id: number; title: string; text?: string; ok: string; resolve: (yes: boolean) => void }

let showNote: ((n: Note) => void) | null = null;
let showQuestion: ((q: Question) => void) | null = null;
let seq = 0;

export const notify = (text: string, tone: Tone = "t") => showNote?.({ id: ++seq, text, tone });
export const ask = (q: Omit<Question, "id" | "resolve">) =>
  new Promise<boolean>((resolve) => (showQuestion ? showQuestion({ ...q, id: ++seq, resolve }) : resolve(false)));

export function bindMeldungen(n: typeof showNote, q: typeof showQuestion) {
  showNote = n;
  showQuestion = q;
  return () => {
    showNote = showQuestion = null;
  };
}

/** Meilensteine im Lesejahr: bei 10, 25, 50, 100 Büchern */
export const milestone = (count: number) => [10, 25, 50, 100].includes(count);
