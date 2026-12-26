import { createPortal } from "react-dom";
import { useEffect, useState, type FormEvent } from "react";

import { errorText, type NookApi } from "./api";
import { sortNotes } from "./buecher";
import { ask, notify } from "./meldungen";
import type { BookNote } from "./types";

function day(added: string) {
  const [y, m, d] = added.split("-");
  const now = new Date();
  if (added === now.toLocaleDateString("sv")) return "heute";
  return `${Number(d)}.${Number(m)}.${Number(y) === now.getFullYear() ? "" : y}`;
}

/** Notizen und Zitate auf der Buchseite, nur für die eigene Person. */
export function Notizen({ api, bookId }: { api: NookApi; bookId: string }) {
  const [notes, setNotes] = useState<BookNote[] | "error" | null>(null);
  const [edit, setEdit] = useState<BookNote | null>(null);
  useEffect(() => {
    api.notes(bookId).then(setNotes, () => setNotes("error"));
  }, [api, bookId]);
  const list = Array.isArray(notes) ? sortNotes(notes) : [];
  const old = edit && list.find((n) => n.id === edit.id);
  const without = (id: string) => (all: BookNote[] | "error" | null) => (Array.isArray(all) ? all.filter((n) => n.id !== id) : all);
  const [busy, setBusy] = useState(false);

  // Blatt bleibt offen, bis der Server bestätigt: bei Funkloch geht kein Text verloren
  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!edit?.text.trim()) return;
    setBusy(true);
    try {
      const saved = await api.saveNote(edit);
      setNotes((all) => [...(without(saved.id)(all) as BookNote[]), saved]);
      setEdit(null);
      notify("Gespeichert");
    } catch (err) {
      notify(errorText(err, "Konnte nicht gespeichert werden"), "e");
    }
    setBusy(false);
  };

  const remove = async (note: BookNote) => {
    if (!(await ask({ title: note.quote ? "Zitat löschen?" : "Notiz löschen?", ok: "Löschen" }))) return;
    try {
      await api.deleteNote(bookId, note.id);
      setNotes(without(note.id));
      setEdit(null);
    } catch (err) {
      notify(errorText(err, "Konnte nicht gelöscht werden"), "e");
    }
  };

  // Antippen daneben schließt nur ohne ungesicherte Änderung
  const dirty = edit && (old ? edit.text !== old.text || edit.page !== old.page || edit.quote !== old.quote : edit.text !== "");

  if (notes === null) return null;
  if (notes === "error") return <div className="small muted">Notizen konnten nicht geladen werden.</div>;
  return (
    <div className="notes">
      <div className="notes-head">
        <span>Notizen &amp; Zitate</span>
        {list.length > 0 && <span className="muted">{list.length}</span>}
      </div>
      <button type="button" className="note-add" onClick={() => setEdit({ id: crypto.randomUUID(), bookId, quote: false, text: "", page: null, added: "" })}>
        <i className="bi bi-plus-lg" /> Notiz oder Zitat
      </button>
      {list.map((n) => (
        <button key={n.id} type="button" className={`note${n.quote ? " quote" : ""}`} onClick={() => setEdit(n)}>
          <span className="note-text">{n.quote ? `„${n.text}“` : n.text}</span>
          <span className="note-meta">
            <span>
              <i className={`bi ${n.quote ? "bi-quote" : "bi-pencil"}`} /> {n.quote ? "Zitat" : "Notiz"}
            </span>
            <span>
              {n.page ? `S. ${n.page} · ` : ""}
              {day(n.added)}
            </span>
          </span>
        </button>
      ))}
      {edit &&
        createPortal(
          <div className="rate-backdrop note-back" onClick={() => !dirty && setEdit(null)}>
            <form className="rate-sheet note-sheet" role="dialog" aria-label="Notiz oder Zitat" onClick={(e) => e.stopPropagation()} onSubmit={(e) => void save(e)}>
              <button type="button" className="info-btn sheet-x" aria-label="Schließen" onClick={() => setEdit(null)}>
                <i className="bi bi-x-lg" />
              </button>
              <div className="note-kind" role="group" aria-label="Art">
                {[false, true].map((quote) => (
                  <button key={String(quote)} type="button" className={edit.quote === quote ? "on" : ""} aria-pressed={edit.quote === quote} onClick={() => setEdit({ ...edit, quote })}>
                    {quote ? "Zitat" : "Notiz"}
                  </button>
                ))}
              </div>
              <textarea autoFocus rows={5} maxLength={4000} aria-label="Text" value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} />
              <div className="note-foot">
                <input type="number" inputMode="numeric" min={1} max={9999} placeholder="Seite" aria-label="Seite (optional)" value={edit.page ?? ""} onChange={(e) => setEdit({ ...edit, page: Math.floor(Number(e.target.value)) || null })} />
                <button type="submit" className="note-save" disabled={busy || !edit.text.trim()}>
                  Speichern
                </button>
              </div>
              {old && (
                <div className="rate-links">
                  <button type="button" className="danger" onClick={() => void remove(old)}>
                    Löschen
                  </button>
                </div>
              )}
            </form>
          </div>,
          document.body,
        )}
    </div>
  );
}
