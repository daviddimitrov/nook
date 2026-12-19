import { useEffect, useState } from "react";

import { bindMeldungen, type Note, type Question } from "./meldungen";

const SHOW_MS = 2800;

/** Laserschrift (Muster A, mittig) und Bestätigungs-Pop-up (Laser öffnet). */
export function Meldungen() {
  const [note, setNote] = useState<Note | null>(null);
  const [dlg, setDlg] = useState<Question | null>(null);
  useEffect(() => bindMeldungen(setNote, setDlg), []);
  useEffect(() => {
    if (!note) return;
    const timer = setTimeout(() => setNote(null), SHOW_MS);
    return () => clearTimeout(timer);
  }, [note]);
  const close = (yes: boolean) => {
    dlg?.resolve(yes);
    setDlg(null);
  };
  useEffect(() => {
    if (!dlg) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dlg]);

  return (
    <>
      {note && (
        <div key={note.id} className={`fx tone-${note.tone}`} role="status">
          <span className="fx-in">
            <span className="fx-txt">{note.text}</span>
            <span className="fx-beam" />
          </span>
        </div>
      )}
      {dlg && (
        <div className="dlg-back" onClick={() => close(false)}>
          <div key={dlg.id} className="dlg" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t" onClick={(e) => e.stopPropagation()}>
            <div className="dlg-t" id="dlg-t">{dlg.title}</div>
            {dlg.text && <p className="dlg-x">{dlg.text}</p>}
            <div className="dlg-btns">
              <button type="button" className="btn" onClick={() => close(false)}>Abbrechen</button>
              <button type="button" className="btn dlg-ok" onClick={() => close(true)}>{dlg.ok}</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
