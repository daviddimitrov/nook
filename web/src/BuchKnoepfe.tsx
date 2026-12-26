import { useEffect, useState } from "react";

import { cache, errorText, type NookApi } from "./api";
import { myCopy } from "./buecher";
import { notify } from "./meldungen";
import { BOOKS_CHANGED, fire, rateLater } from "./poll";
import type { Book, BookHit } from "./types";

/** Ein Buch eines Freundes einsortieren, mit denselben Knöpfen wie auf der Suchseite. */
export function BuchKnoepfe({ api, hit, onDone }: { api: NookApi; hit: BookHit; onDone: () => void }) {
  const [books, setBooks] = useState<Book[] | null>(() => cache.get<Book[]>("books"));
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.books().then(setBooks, () => undefined);
  }, [api]);
  // Erst wenn das eigene Regal da ist: „Merken“ würde sonst einen vorhandenen Eintrag überschreiben
  if (!books) return null;
  const mine = myCopy(books, hit);

  const run = (save: () => Promise<Book>, then: (saved: Book) => void) => {
    setBusy(true);
    save().then(
      (saved) => {
        cache.set("books", [...(cache.get<Book[]>("books") ?? books).filter((x) => x.id !== saved.id), saved]);
        fire(BOOKS_CHANGED);
        onDone();
        then(saved);
      },
      (e: unknown) => {
        setBusy(false);
        notify(errorText(e, "Das hat nicht geklappt"), "e");
      },
    );
  };
  const started = () => notify("Viel Spaß beim Lesen");
  const button = (icon: string, text: string, onClick: () => void) => (
    <button type="button" className="chip-btn big" disabled={busy} onClick={onClick}>
      <i className={`bi bi-${icon}`} /> {text}
    </button>
  );

  return (
    <div className="ti-btns">
      {mine?.status === "gelesen" ? (
        button("arrow-repeat", "Noch mal lesen", () => run(() => api.updateBook(mine.id, { again: true }), started))
      ) : (
        <>
          {mine?.status !== "lese" && button("book", "Lese ich gerade", () => run(() => (mine ? api.updateBook(mine.id, { status: "lese" }) : api.addBook(hit, "lese")), started))}
          {button("check2-circle", "Habe ich gelesen", () => run(() => (mine ? Promise.resolve(mine) : api.addBook(hit, "merk")), (b) => rateLater(b.id)))}
          {!mine && button("bookmark", "Merkliste", () => run(() => api.addBook(hit, "merk"), () => notify("Gemerkt", "p")))}
        </>
      )}
    </div>
  );
}
