import { useState } from "react";

import { errorText, type NookApi } from "./api";
import { Bewerten } from "./Bewerten";
import { goodreadsRows, type GoodreadsResult, type GoodreadsRow } from "./goodreads";
import { notify } from "./meldungen";
import { BOOKS_CHANGED, fire } from "./poll";
import type { BookHit } from "./types";

const URL_IMPORT = "https://www.goodreads.com/review/import";
const BATCH = 8; // wie MAX in goodreads.py
const LABEL = { "read": "Gelesen", "currently-reading": "Lese ich gerade", "to-read": "Merkliste" } as const;
type Shelf = keyof typeof LABEL;
type Result = { row: GoodreadsRow; result: GoodreadsResult; hit?: BookHit };
const toRate = (list: Result[]) => list.flatMap((r) => (r.result === "bewerten" && r.hit ? [{ row: r.row, hit: r.hit }] : []));

/** Nachgezeichneter Ausschnitt der Goodreads-Seite, mark = markierter Knopf. */
function Shot({ mark }: { mark: "export" | "download" }) {
  return (
    <div className="gr-shot" aria-hidden="true">
      <div className="gr-shot-h">goodreads</div>
      <div className="gr-shot-b">
        <b>Import and export</b>
        <p>Export your Goodreads library to a CSV file.</p>
        <span className={`gr-shot-btn${mark === "export" ? " mk" : ""}`}>Export Library</span>
        <p>Your export from {new Date().toLocaleDateString("de-DE")} – <u className={mark === "download" ? "mk" : ""}>Download</u></p>
      </div>
    </div>
  );
}

/** Goodreads-Import (Entwurf A): Anleitung in 3 Schritten, dann Fortschritt und Ergebnis. */
export function Goodreads({ api, onClose }: { api: NookApi; onClose: () => void }) {
  const [step, setStep] = useState(0);
  const [rows, setRows] = useState<GoodreadsRow[] | null>(null);
  const [done, setDone] = useState(0);
  const [results, setResults] = useState<Result[]>([]);
  const [ratings, setRatings] = useState<Record<string, number | null>>({});
  const [years, setYears] = useState<Record<string, number>>({});
  const [saving, setSaving] = useState(false);
  const [finished, setFinished] = useState(false);
  const [find, setFind] = useState<{ row: GoodreadsRow; q: string; hits: BookHit[] } | null>(null);

  const start = async (file: File) => {
    const list = goodreadsRows(await file.text());
    if (!list?.length) {
      notify(list ? "In der Datei sind keine Bücher" : "Das ist keine Goodreads-Datei (goodreads_library_export.csv)", "e");
      return;
    }
    setRows(list);
    // Lese ich gerade zuerst: wenige, sofort sichtbar
    const order = [...list].sort((a, b) => Number(b.shelf === "currently-reading") - Number(a.shelf === "currently-reading"));
    const out: typeof results = [];
    for (let i = 0; i < order.length; i += BATCH) {
      const part = order.slice(i, i + BATCH);
      try {
        const res = await api.goodreads(part);
        part.forEach((row, n) => out.push({ row, result: res[n]?.result ?? "fehlt", hit: res[n]?.hit }));
      } catch (e) {
        notify(errorText(e, "Ein Teil hat nicht geklappt, nochmal versuchen hilft"), "e");
        part.forEach((row) => out.push({ row, result: "fehlt" }));
      }
      setDone(i + part.length);
      setResults([...out]);
    }
    fire(BOOKS_CHANGED);
    setYears(Object.fromEntries(toRate(out).map((r) => [r.hit.googleId, Number(r.row.read.slice(0, 4)) || 0])));
    setFinished(true);
  };
  // Gelesen ohne Sterne: erst mit Herzen speichern, in Paketen wie beim Import
  const saveRated = async () => {
    setSaving(true);
    const todo = rate.map(({ row, hit }) => ({ ...row, hit, rating: ratings[hit.googleId] ?? 0, read: years[hit.googleId] ? `${years[hit.googleId]}/01/01` : "" }));
    try {
      for (let i = 0; i < todo.length; i += BATCH) await api.goodreads(todo.slice(i, i + BATCH));
      setResults(results.map((r) => (r.result === "bewerten" ? { ...r, result: "neu" } : r)));
      fire(BOOKS_CHANGED);
    } catch (e) {
      notify(errorText(e, "Speichern hat nicht geklappt, nochmal versuchen"), "e");
    } finally {
      setSaving(false);
    }
  };
  const search = (row: GoodreadsRow, q: string) => {
    setFind({ row, q, hits: find?.row === row ? find.hits : [] });
    if (q.trim().length >= 2) api.searchBooks(q).then((hits) => setFind((f) => f && f.row === row ? { ...f, hits: hits.slice(0, 5) } : f), () => undefined);
  };
  const pick = (row: GoodreadsRow, hit: BookHit) => {
    api.goodreads([{ ...row, hit }]).then(
      () => {
        setResults(results.map((r) => (r.row === row ? { ...r, result: "neu" } : r)));
        setFind(null);
        fire(BOOKS_CHANGED);
      },
      (e: unknown) => notify(errorText(e, "Speichern hat nicht geklappt"), "e"),
    );
  };

  const count = (shelf: Shelf, all = false) => (all ? rows ?? [] : results.map((r) => r.row)).filter((r) => r.shelf === shelf).length;
  const added = (shelf: Shelf) => results.filter((r) => r.result === "neu" && r.row.shelf === shelf).length;
  const missing = results.filter((r) => r.result === "fehlt");
  const rate = toRate(results);
  const open = rate.filter((r) => ratings[r.hit.googleId] == null).length;
  const skipped = results.filter((r) => r.result === "da").length;

  return (
    <div className="regal goodreads" role="dialog" aria-label="Goodreads-Import">
      <div className="regal-top">
        <b className="mono">{rows ? "" : `Schritt ${step + 1} von 3`}</b>
        {(!rows || finished) && <button type="button" className="chip-btn" onClick={onClose}>Schließen</button>}
      </div>
      {!rows && (
        <div className="gr-dots">{[0, 1, 2].map((i) => <i key={i} className={i <= step ? "on" : ""} />)}</div>
      )}

      {!rows && step === 0 && (
        <>
          <h2 className="gr-h">Öffne Goodreads</h2>
          <p className="gr-p">Am besten im Browser, nicht in der Goodreads-App. Melde dich dort an.</p>
          <Shot mark="export" />
          <p className="gr-p">Tippe auf <b>Export Library</b>.</p>
          <a className="gr-link" href={URL_IMPORT} target="_blank" rel="noreferrer"><i className="bi bi-box-arrow-up-right" /> goodreads.com/review/import öffnen</a>
        </>
      )}
      {!rows && step === 1 && (
        <>
          <h2 className="gr-h">Datei laden</h2>
          <p className="gr-p">Nach ein paar Sekunden erscheint darunter ein Link. Tippe auf <b>Download</b>. Kommt keiner, lade die Seite neu.</p>
          <Shot mark="download" />
        </>
      )}
      {!rows && step === 2 && (
        <>
          <h2 className="gr-h">Hier hochladen</h2>
          <p className="gr-p">Die Datei goodreads_library_export.csv liegt in deinen Downloads (iPhone: Dateien-App).</p>
          <label className="gr-drop">
            <i className="bi bi-filetype-csv" />
            <b>CSV-Datei auswählen</b>
            <small>goodreads_library_export.csv</small>
            <input type="file" accept=".csv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void start(f); }} />
          </label>
          <p className="gr-p small">Gelesen, Lese ich gerade und Merkliste kommen mit. 5 Sterne werden 3 Herzen, 4 Sterne 2, 1 bis 3 Sterne 1. Bücher ohne Sterne bewertest du danach. Das Lesedatum wird zum Lesejahr. Was schon in Purl steht, bleibt, wie es ist.</p>
        </>
      )}
      {!rows && (
        <div className="gr-foot">
          {step > 0 && <button type="button" className="link-muted" onClick={() => setStep(step - 1)}>Zurück</button>}
          {step < 2 && <button type="button" className="chip-btn big" onClick={() => setStep(step + 1)}>Weiter</button>}
        </div>
      )}

      {rows && !finished && (
        <>
          <h2 className="gr-h">Purl holt deine Bücher …</h2>
          <p className="gr-p">{rows.length} Bücher in der Datei. Purl sucht zu jedem die deutsche Ausgabe. Lass die Seite offen.</p>
          {(Object.keys(LABEL) as Shelf[]).filter((s) => count(s, true)).map((s) => (
            <div key={s} className="gr-prog">
              <span>{LABEL[s]}</span>
              <span className="mono">{count(s)} / {count(s, true)}</span>
              <div className="regal-bar"><i style={{ width: `${(count(s) / count(s, true)) * 100}%` }} /></div>
            </div>
          ))}
          <p className="gr-p mono">{done} von {rows.length}</p>
        </>
      )}

      {rows && finished && rate.length > 0 && (
        <>
          <h2 className="gr-h">Wie fandest du sie?</h2>
          <p className="gr-p">{rate.length} gelesene Bücher haben bei Goodreads keine Sterne.</p>
          <Bewerten
            books={rate.map(({ hit }) => ({ id: hit.googleId, title: hit.title, author: hit.author, cover: hit.cover }))}
            ratings={ratings}
            years={years}
            onRate={(id, n) => setRatings({ ...ratings, [id]: n })}
            onYear={(id, y) => setYears({ ...years, [id]: y })}
          />
          <button type="button" className="chip-btn big" disabled={saving || open > 0} onClick={() => void saveRated()}>
            {saving ? "Speichert …" : open ? `Noch ${open} bewerten` : "Fertig"}
          </button>
        </>
      )}

      {rows && finished && !rate.length && (
        <>
          <h2 className="gr-h">{results.filter((r) => r.result === "neu").length} Bücher sind da</h2>
          <div className="gr-sum">
            {(Object.keys(LABEL) as Shelf[]).map((s) => <div key={s}><b>{added(s)}</b>{LABEL[s]}</div>)}
          </div>
          {skipped > 0 && <p className="gr-p">{skipped} übersprungen, schon in deiner Liste.</p>}
          {missing.length > 0 && <p className="gr-p">{missing.length} hat Purl nicht gefunden:</p>}
          {missing.map(({ row }) => (
            <div key={`${row.title}|${row.author}`} className="gr-miss">
              <div className="gr-miss-row">
                <div><b>{row.title}</b><small>{row.author}</small></div>
                <button type="button" className="chip-btn" onClick={() => search(row, `${row.title} ${row.author}`)}>Suchen</button>
              </div>
              {find?.row === row && (
                <div className="regal-find">
                  <input className="input" value={find.q} onChange={(e) => search(row, e.target.value)} aria-label="Titel oder Autor" />
                  {find.hits.map((h) => (
                    <button key={h.googleId} type="button" className="regal-hit" onClick={() => pick(row, h)}>
                      <b>{h.title}</b> <small>{h.author}</small>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
          <button type="button" className="chip-btn big" onClick={onClose}>Zum Regal</button>
        </>
      )}
    </div>
  );
}
