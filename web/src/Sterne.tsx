import { cache } from "./api";
import { compareWith } from "./buecher";
import { Cover } from "./BuecherRueckblick";
import type { Book } from "./types";

/** Bedeutung der Stufen (Davids Wahl 28.12.): 1 bis 5 Sterne, 0 = abgebrochen. */
export const STUFEN: { name: string; text: string }[] = [
  { name: "Abgebrochen", text: "" },
  { name: "Geht so", text: "War nicht meins" },
  { name: "Okay", text: "Kann man lesen" },
  { name: "Gut", text: "Gern gelesen" },
  { name: "Sehr gut", text: "Empfehle ich weiter" },
  { name: "Lieblingsbuch", text: "Vergesse ich nie" },
];

/** 1 bis 5 Sterne, 0 = abgebrochen. */
export function Stars({ rating, big = false }: { rating: number; big?: boolean }) {
  if (rating === 0)
    return (
      <span className={`stars broken${big ? " big" : ""}`} aria-label="abgebrochen">
        <i className="bi bi-bookmark-x-fill" />
      </span>
    );
  return (
    <span className={`stars${big ? " big" : ""}`} aria-label={`${rating} von 5 Sternen`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <i key={n} className={`bi ${n <= rating ? "bi-star-fill" : "bi-star"}`} />
      ))}
    </span>
  );
}

export type Rated = Pick<Book, "id" | "title" | "author" | "cover" | "rating" | "ratedAt" | "genre">;

/** Bewerten: ein Regalbrett je Stufe mit eigenen Büchern als Maßstab (ohne Bücher steht der Satz da), ein Tipp stellt das Buch dazu.
 * book: das Buch, um das es geht. recent: gerade bewertet, aber noch nicht in der gespeicherten Liste. */
export function StarList({ rating, book, recent = [], disabled, onRate }: { rating?: number | null; book?: { id: string; author: string; genre?: string | null }; recent?: Rated[]; disabled?: boolean; onRate: (n: number) => void }) {
  const saved = (cache.get<Book[]>("books") ?? []).filter((b) => b.status === "gelesen" && !recent.some((r) => r.id === b.id));
  return (
    <div className="star-list">
      {[5, 4, 3, 2, 1].map((n) => {
        const like = compareWith<Rated>([...recent, ...saved], n, book);
        return (
          <button key={n} type="button" className={rating === n ? "on" : ""} aria-pressed={rating === n} disabled={disabled} onClick={() => onRate(n)}>
            <span>
              <Stars rating={n} />
              <b>{STUFEN[n].name}</b>
              {!like.length && <small>{STUFEN[n].text}</small>}
            </span>
            <span className="star-row" aria-hidden="true">
              {like.map((b) => (
                <Cover key={b.id} src={b.cover} title={b.title} eager />
              ))}
              <i className={`bi ${rating === n ? "bi-check-lg" : "bi-plus-lg"}`} />
            </span>
          </button>
        );
      })}
      <button type="button" className={`star-abort${rating === 0 ? " on" : ""}`} aria-pressed={rating === 0} disabled={disabled} onClick={() => onRate(0)}>
        Abgebrochen
      </button>
    </div>
  );
}
