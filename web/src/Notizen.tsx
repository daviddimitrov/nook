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

/** Verkleinertes JPEG (base64). 2000 px, sonst ist eine ganze Buchseite nicht lesbar. */
async function shrink(file: File) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const k = Math.min(1, 2000 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * k);
    c.height = Math.round(img.naturalHeight * k);
    c.getContext("2d")?.drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85).split(",")[1];
  } finally {
    URL.revokeObjectURL(url);
  }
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
  const [reading, setReading] = useState(false);

  const read = async (file: File, noteId: string) => {
    setReading(true);
    try {
      const { text, page } = await api.notePhoto(await shrink(file));
      if (!text) notify("Kein Text erkannt. Näher ran oder mehr Licht.", "e");
      // Anhängen statt ersetzen: Getipptes bleibt. Blatt inzwischen zu oder anderer Eintrag: nichts tun.
      else setEdit((e) => (e?.id === noteId ? { ...e, text: [e.text.trim(), text].filter(Boolean).join(" "), page: e.page ?? page } : e));
    } catch (err) {
      notify(errorText(err, "Foto konnte nicht gelesen werden"), "e");
    }
    setReading(false);
  };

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
              {edit.quote && (
                <div className="note-photo" aria-live="polite">
                  {reading ? (
                    <span className="note-add">Text wird gelesen …</span>
                  ) : (
                    [true, false].map((camera) => (
                      <label key={String(camera)} className="note-add">
                        <i className={`bi ${camera ? "bi-camera" : "bi-image"}`} /> {camera ? "Foto" : "Mediathek"}
                        <input
                          type="file"
                          accept="image/*"
                          capture={camera ? "environment" : undefined}
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file) void read(file, edit.id);
                          }}
                        />
                      </label>
                    ))
                  )}
                </div>
              )}
              <textarea autoFocus rows={edit.text.length > 200 ? 12 : 5} maxLength={4000} aria-label="Text" value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} />
              <div className="note-foot">
                <input type="number" inputMode="numeric" min={1} max={9999} placeholder="Seite" aria-label="Seite (optional)" value={edit.page ?? ""} onChange={(e) => setEdit({ ...edit, page: Math.floor(Number(e.target.value)) || null })} />
                <button type="submit" className="note-save" disabled={busy || reading || !edit.text.trim()}>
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
