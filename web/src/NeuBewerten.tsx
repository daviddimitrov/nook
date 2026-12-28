import { useEffect, useState } from "react";

import { cache, errorText, type NookApi } from "./api";
import { Bewerten } from "./Bewerten";
import { unrated } from "./buecher";
import { notify } from "./meldungen";
import type { Book } from "./types";

/** Alte Bücher (3 Herzen) Buch für Buch mit Sternen bewerten. Jeder Tipp speichert sofort, aufhören geht jederzeit. */
export function NeuBewerten({ api, onOpen }: { api: NookApi; onOpen: (n: number) => void }) {
  const [books, setBooks] = useState<Book[] | null>(null); // Liste beim Öffnen, bleibt fest: Zurück zeigt auch schon Bewertete
  const [ratings, setRatings] = useState<Record<string, number | null>>({});
  useEffect(() => {
    api.books().then(
      (all) => {
        cache.set("books", all);
        setBooks(unrated(all));
      },
      (err) => notify(errorText(err, "Konnte nicht geladen werden"), "e"),
    );
  }, [api]);
  const done = books?.filter((b) => ratings[b.id] != null).length ?? 0;
  const open = books ? books.length - done : null;
  useEffect(() => {
    if (open !== null) onOpen(open);
  }, [open, onOpen]);

  if (!books) return null;
  if (!books.length || !open)
    return (
      <div className="rate-end">
        <i className="bi bi-stars" />
        <h2>Alle Bücher haben Sterne</h2>
        <a className="btn primary" href="#">
          Zu meinen Büchern
        </a>
      </div>
    );
  const rate = (id: string, rating: number) => {
    const before = ratings[id] ?? null;
    setRatings((r) => ({ ...r, [id]: rating }));
    api.updateBook(id, { status: "gelesen", rating }).then(
      (saved) => cache.set("books", (cache.get<Book[]>("books") ?? []).map((x) => (x.id === id ? saved : x))),
      () => {
        setRatings((r) => ({ ...r, [id]: before }));
        notify("Konnte nicht gespeichert werden", "e");
      },
    );
  };
  return (
    <>
      <div className="regal-bar" role="progressbar" aria-valuemin={0} aria-valuemax={books.length} aria-valuenow={done}>
        <i style={{ width: `${(done / books.length) * 100}%` }} />
      </div>
      <p className="rate-count">
        {done} von {books.length}
      </p>
      <Bewerten books={books} ratings={ratings} onRate={rate} />
    </>
  );
}
