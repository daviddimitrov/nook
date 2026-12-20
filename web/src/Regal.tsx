import { useEffect, useState } from "react";

import { errorText, type NookApi } from "./api";
import { Hearts } from "./Buecher";
import { ask, notify } from "./meldungen";
import { BOOKS_CHANGED, fire, REGAL_CHANGED } from "./poll";
import { decided, nextOpen, toImport } from "./regal";
import type { BookHit, RegalItem } from "./types";

const RATINGS = [1, 2, 3, 0] as const;
const THIS_YEAR = new Date().getFullYear();
const YEARS = Array.from({ length: 40 }, (_, i) => THIS_YEAR - i);

/** Wizard für den Regal-Stapel (Entwurf B): ein Buch nach dem anderen, später weitermachen jederzeit. */
export function Regal({ api, onClose }: { api: NookApi; onClose: () => void }) {
  const [items, setItems] = useState<RegalItem[] | null>(null);
  const [at, setAt] = useState(0);
  const [pick, setPick] = useState(false); // Lesejahr + Herzen
  const [year, setYear] = useState(0);
  const [find, setFind] = useState<{ q: string; hits: BookHit[] } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.regal().then(
      (list) => {
        setItems(list);
        const n = nextOpen(list);
        setAt(n < 0 ? list.length : n);
      },
      () => setItems([]),
    );
  }, [api]);

  if (!items) return null;
  const item = items[at];
  const count = items.length;

  const save = (patch: Parameters<NookApi["regalSet"]>[1]) => {
    if (!item) return;
    setBusy(true);
    api
      .regalSet(item.id, patch)
      .then((next) => {
        const list = items.map((i) => (i.id === next.id ? next : i));
        setItems(list);
        if (patch.status !== undefined) {
          setPick(false);
          setYear(0);
          setFind(null);
          const n = nextOpen(list, at + 1);
          setAt(n < 0 ? list.length : at + 1);
        } else setFind(null);
      })
      .catch((e: unknown) => notify(errorText(e, "Speichern hat nicht geklappt"), "e"))
      .finally(() => setBusy(false));
  };
  const search = (q: string) => {
    setFind({ q, hits: find?.hits ?? [] });
    if (q.trim().length >= 2) api.searchBooks(q).then((hits) => setFind({ q, hits: hits.slice(0, 5) }), () => undefined);
  };
  const finish = () => {
    setBusy(true);
    api
      .regalFinish()
      .then((n) => {
        notify(`${n} Bücher übernommen`);
        fire(BOOKS_CHANGED);
        fire(REGAL_CHANGED);
        onClose();
      })
      .catch((e: unknown) => notify(errorText(e, "Import hat nicht geklappt"), "e"))
      .finally(() => setBusy(false));
  };
  const cancel = async () => {
    if (!(await ask({ title: "Import abbrechen?", text: "Alle erkannten Bücher aus dem Stapel sind dann weg.", ok: "Abbrechen und verwerfen" }))) return;
    await api.regalDrop().catch(() => undefined);
    fire(REGAL_CHANGED);
    onClose();
  };

  return (
    <div className="regal" role="dialog" aria-label="Regal-Import">
      <div className="regal-top">
        <b>{item ? `Buch ${at + 1} von ${count}` : "Alles geprüft"}</b>
        <button type="button" className="chip-btn" onClick={onClose}>Später weiter</button>
      </div>
      <div className="regal-bar"><i style={{ width: `${count ? (decided(items) / count) * 100 : 0}%` }} /></div>

      {!item ? (
        <div className="regal-end">
          <p>{toImport(items)} Bücher kommen in deine Liste.</p>
          <button type="button" className="chip-btn big" disabled={busy} onClick={finish}>Import abschließen</button>
          {at > 0 && <button type="button" className="link-muted" onClick={() => setAt(count - 1)}>Zurück</button>}
          <button type="button" className="link-danger" onClick={() => void cancel()}>Verwerfen</button>
        </div>
      ) : (
        <>
          <div className="regal-card">
            {item.crop && <img className="regal-crop" src={item.crop} alt="Gedrehter Rücken" />}
            {item.hit?.cover ? <img className="regal-cover" src={item.hit.cover} alt="" /> : <div className="regal-cover none">?</div>}
          </div>
          <div className="regal-title">
            <b>{item.hit?.title ?? item.title}</b>
            <small>{item.hit ? item.hit.author : "Nicht erkannt"}</small>
            {item.title && <small className="regal-read">Vom Rücken gelesen: „{item.title}“{item.author ? `, ${item.author}` : ""}</small>}
            {item.have && <span className="regal-have">Schon in deiner Liste</span>}
          </div>

          {find ? (
            <div className="regal-find">
              <input type="search" autoFocus placeholder="Titel oder Autor" value={find.q} onChange={(e) => search(e.target.value)} />
              {find.hits.map((h) => (
                <button key={h.googleId} type="button" className="regal-hit" onClick={() => save({ hit: h })}>
                  <b>{h.title}</b> <small>{h.author}</small>
                </button>
              ))}
              <button type="button" className="link-muted" onClick={() => setFind(null)}>Schließen</button>
            </div>
          ) : item.have ? (
            <button type="button" className="chip-btn big" disabled={busy} onClick={() => save({ status: "nein" })}>Weiter</button>
          ) : pick ? (
            <div className="regal-pick">
              <label>
                Lesejahr
                <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
                  <option value={0}>unbekannt</option>
                  {YEARS.map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </label>
              <div className="regal-hearts">
                {RATINGS.map((r) => (
                  <button key={r} type="button" className="rate-btn" disabled={busy} onClick={() => save({ status: "gelesen", rating: r, year })}>
                    <Hearts rating={r} big />
                  </button>
                ))}
              </div>
              <button type="button" className="link-muted" onClick={() => setPick(false)}>Zurück</button>
            </div>
          ) : (
            <div className="regal-btns">
              <button type="button" className="g" disabled={busy || !item.hit} onClick={() => setPick(true)}>Gelesen</button>
              <button type="button" className="l" disabled={busy || !item.hit} onClick={() => save({ status: "lese" })}>Lese gerade</button>
              <button type="button" className="m" disabled={busy || !item.hit} onClick={() => save({ status: "merk" })}>Merken</button>
              <button type="button" className="n" disabled={busy} onClick={() => save({ status: "nein" })}>Nein</button>
            </div>
          )}
          {!find && !pick && (
            <div className="regal-foot">
              <button type="button" className="link-muted" onClick={() => setFind({ q: "", hits: [] })}>{item.hit ? "Falsch erkannt? Per Titel suchen" : "Per Titel suchen"}</button>
              {at > 0 && <button type="button" className="link-muted" onClick={() => setAt(at - 1)}>Zurück</button>}
            </div>
          )}
        </>
      )}
    </div>
  );
}
