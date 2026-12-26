import { useEffect, useState } from "react";

import { cache, type NookApi } from "./api";
import { BuchKnoepfe } from "./BuchKnoepfe";
import { Hearts } from "./Buecher";
import { Cover } from "./BuecherRueckblick";
import { notify } from "./meldungen";
import type { Book, BookHit, LovedBook } from "./types";

const hitOf = (b: LovedBook, blurb?: string | null): BookHit => ({ googleId: b.id, title: b.title, author: b.author, cover: b.cover, published: b.published, genre: b.genre, pages: b.pages, blurb });

/** Freundesprofil: Bücher, die der Freund mit 3 Herzen bewertet hat und die du nicht kennst. */
export function FreundeGeliebt({ api, friend, name }: { api: NookApi; friend: string; name: string }) {
  const [books, setBooks] = useState<LovedBook[]>([]);
  const [open, setOpen] = useState<LovedBook | null>(null);
  const [blurb, setBlurb] = useState<string | null>(null);

  useEffect(() => {
    api.loved(friend).then(setBooks, () => undefined);
  }, [api, friend]);

  // Klappentext steht nicht im Regal des Freundes, also beim Öffnen bei Google Books holen
  useEffect(() => {
    setBlurb(null);
    if (!open) return;
    let stale = false;
    api.searchBooks(`${open.title} ${open.author}`).then(
      (hits) => !stale && setBlurb((hits.find((h) => h.googleId === open.id) ?? hits.find((h) => h.blurb))?.blurb ?? null),
      () => undefined,
    );
    return () => {
      stale = true;
    };
  }, [api, open]);

  const keep = (b: LovedBook) =>
    api.addBook(hitOf(b, blurb), "merk").then(
      (added: Book) => {
        cache.set("books", [...(cache.get<Book[]>("books") ?? []).filter((x) => x.id !== added.id), added]);
        setBooks((all) => all.filter((x) => x.id !== b.id));
        setOpen(null);
        notify("Gemerkt", "p");
      },
      () => notify("Das hat nicht geklappt", "e"),
    );

  if (books.length === 0) return null;
  return (
    <>
      <div className="section-head static">
        <span>{name} liebt es, du kennst es nicht</span>
        <span className="rule" />
      </div>
      <div className="carousel">
        {books.map((b) => (
          <div key={b.id} className="car-item">
            <button type="button" className="car-open" aria-label={b.title} onClick={() => setOpen(b)}>
              <Cover src={b.cover} title={b.title} className="book-cover car-cover" />
            </button>
            <button type="button" className="car-mk" aria-label={`${b.title} auf die Merkliste`} onClick={() => void keep(b)}>
              <i className="bi bi-bookmark-plus" />
            </button>
          </div>
        ))}
      </div>
      {open && (
        <div className="rate-backdrop" onClick={(e) => e.target === e.currentTarget && setOpen(null)}>
          <div className="rate-sheet bubble-sheet" role="dialog" aria-label={open.title}>
            <button type="button" className="rate-x" aria-label="Schließen" onClick={() => setOpen(null)}>
              <i className="bi bi-x-lg" />
            </button>
            <div className="bubble-who">{name} liebt es</div>
            <Cover src={open.cover} title={open.title} className="book-cover rate-cover" />
            <div className="rate-title">{open.title}</div>
            <div className="muted small">
              {open.author}
              {open.published ? ` · ${open.published.slice(0, 4)}` : ""}
            </div>
            {(open.genre || open.pages) && (
              <div className="ti-meta">
                {open.genre && <span>{open.genre}</span>}
                {open.pages && <span>{open.pages} Seiten</span>}
              </div>
            )}
            <Hearts rating={3} big />
            {blurb && <p className="ti-blurb">{blurb}</p>}
            <BuchKnoepfe
              api={api}
              hit={hitOf(open, blurb)}
              onDone={() => {
                setBooks((all) => all.filter((x) => x.id !== open.id));
                setOpen(null);
              }}
            />
          </div>
        </div>
      )}
    </>
  );
}
