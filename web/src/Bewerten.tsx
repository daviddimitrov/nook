import { useRef, useState } from "react";

import { Cover } from "./BuecherRueckblick";
import { dotRange, gestureOf } from "./Empfehlungen";
import { StarList } from "./Sterne";

const NOW = new Date().getFullYear();
/** Jahre: 0 = „Früher“ (unbekannt), dann dieses Jahr rückwärts 30 Jahre */
const YEARS = [0, ...Array.from({ length: 30 }, (_, i) => NOW - i)];

export type Rateable = { id: string; title: string; author: string; cover?: string | null; genre?: string | null; oldHearts?: number | null };

/** Gelesene Bücher bewerten, eins nach dem anderen im Karussell wie die Empfehlungen.
 * Sterne oder Abgebrochen tippen springt zum nächsten offenen Buch. Jahr vorher wählen, Standard Früher.
 * Ohne onYear (Neu bewerten): keine Jahre, dafür Zurück und Später. */
export function Bewerten({ books, ratings, years, onRate, onYear }: {
  books: Rateable[];
  ratings: Record<string, number | null | undefined>; // 0 = abgebrochen
  years?: Record<string, number | undefined>;
  onRate: (id: string, rating: number) => void;
  onYear?: (id: string, year: number) => void;
}) {
  const [at, setAt] = useState(0);
  const [ratedAt, setRatedAt] = useState<Record<string, string>>({}); // hier bewertet: gleich Maßstab fürs nächste Buch
  const start = useRef<number | null>(null);
  const i = Math.min(at, books.length - 1);
  const b = books[i];
  if (!b) return null;
  const go = (to: number) => setAt(Math.max(0, Math.min(books.length - 1, to)));
  const rate = (n: number) => {
    onRate(b.id, n);
    setRatedAt({ ...ratedAt, [b.id]: new Date().toISOString() });
    const next = [...books.keys()].map((k) => (i + 1 + k) % books.length).find((k) => k !== i && ratings[books[k].id] == null); // am Ende zurück zu Übersprungenen
    if (next !== undefined) setAt(next);
  };
  const [from, to] = dotRange(i, books.length);
  const side = (x: Rateable, cls: string, to: number) => (
    <button key={x.id} type="button" className={`rc-side ${cls} rate-side`} aria-label={x.title} onClick={() => go(to)}>
      <Cover src={x.cover} title={x.title} className="rc-cover" />
    </button>
  );
  return (
    <div className="rc rate">
      <div
        className="rc-car"
        onPointerDown={(e) => (start.current = e.clientX)}
        onPointerUp={(e) => {
          const g = start.current === null ? null : gestureOf(e.clientX - start.current);
          start.current = null;
          if (g) go(i + (g === "next" ? 1 : -1));
        }}
      >
        {i > 0 && side(books[i - 1], "l", i - 1)}
        {i < books.length - 1 && side(books[i + 1], "r", i + 1)}
        <div className="rc-main" key={b.id}>
          <Cover src={b.cover} title={b.title} className="rc-cover" eager />
        </div>
      </div>
      <div className="rc-dots" aria-label={`Buch ${i + 1} von ${books.length}`}>
        {books.slice(from, to).map((x, k) => <i key={x.id} className={from + k === i ? "on" : ratings[x.id] != null ? "done" : ""} />)}
      </div>
      <div className="rc-info">
        <h2 className="rc-title">{b.title}</h2>
        <div className="muted">
          {b.author}
          {b.oldHearts ? (
            <span className="rate-old" aria-label={`bisher ${b.oldHearts} von 3 Herzen`}>
              {" · bisher "}
              {Array.from({ length: b.oldHearts }, (_, k) => <i key={k} className="bi bi-heart-fill" />)}
            </span>
          ) : null}
        </div>
      </div>
      {onYear && (
        <>
          <span className="muted rate-q">Wann gelesen?</span>
          <div className="welcome-years">
            {YEARS.map((y) => (
              <button key={y} type="button" className={(years?.[b.id] ?? 0) === y ? "sel" : ""} onClick={() => onYear(b.id, y)}>
                {y || "Früher"}
              </button>
            ))}
          </div>
        </>
      )}
      <StarList rating={ratings[b.id]} book={b} recent={books.filter((x) => ratedAt[x.id]).map((x) => ({ ...x, rating: ratings[x.id], ratedAt: ratedAt[x.id] }))} onRate={rate} />
      {!onYear && (
        <div className="rate-nav">
          <button type="button" disabled={i === 0} onClick={() => go(i - 1)}>
            <i className="bi bi-chevron-left" /> Zurück
          </button>
          <button type="button" disabled={i === books.length - 1} onClick={() => go(i + 1)}>
            Später <i className="bi bi-chevron-right" />
          </button>
        </div>
      )}
    </div>
  );
}
