import { useEffect, useState } from "react";

import { errorText, type NookApi } from "./api";
import type { Book, Friend } from "./types";

const KIND = { lese: "lese", gelesen: "bewertet", merk: "merk" } as const;
const WHAT = { lese: "liest du gerade", bewertet: "mit deinen Herzen", merk: "auf deiner Merkliste" } as const;

/** Buch an ausgewählte Freunde teilen. Es gibt kein „Alle“: jede Person wird einzeln angehakt. */
export function ShareSheet({ api, book, onClose, onSent }: { api: NookApi; book: Book; onClose: () => void; onSent: (text: string) => void }) {
  const [friends, setFriends] = useState<Friend[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [error, setError] = useState("");
  const kind = KIND[book.status];
  useEffect(() => {
    api.friends().then((f) => setFriends(f.friends), () => setError("Freunde nicht erreichbar"));
  }, [api]);
  const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  const send = () =>
    api.share(book.id, kind, picked).then(
      () => {
        onSent(`${book.title} geteilt mit ${picked.length === 1 ? friends?.find((f) => f.id === picked[0])?.name : `${picked.length} Freunden`}.`);
        onClose();
      },
      (e: unknown) => setError(errorText(e, "Teilen hat nicht geklappt.")),
    );
  return (
    <div className="rate-backdrop share-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="rate-sheet share-sheet" role="dialog" aria-label={`${book.title} teilen`}>
        <button type="button" className="rate-x" aria-label="Schließen" onClick={onClose}>
          <i className="bi bi-x-lg" />
        </button>
        <div className="rate-title">Teilen: {book.title}</div>
        <div className="media-where">{WHAT[kind]}</div>
        {friends === null && !error && <div className="empty">Lädt …</div>}
        {friends?.length === 0 && <div className="empty">Noch keine Freunde. Lade sie im Menü unter Freunde ein.</div>}
        <div className="share-checks">
          {friends?.map((f) => (
            <button key={f.id} type="button" className={`share-check${picked.includes(f.id) ? " on" : ""}`} aria-pressed={picked.includes(f.id)} onClick={() => toggle(f.id)}>
              <i className={`bi ${picked.includes(f.id) ? "bi-check-circle-fill" : "bi-circle"}`} /> {f.name}
            </button>
          ))}
        </div>
        {error && <div className="small error-text">{error}</div>}
        <button type="button" className="btn share-btn" disabled={picked.length === 0} onClick={send}>
          {picked.length ? `Teilen mit ${picked.length}` : "Freunde anhaken"}
        </button>
      </div>
    </div>
  );
}
