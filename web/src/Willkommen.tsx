import { useEffect, useRef, useState } from "react";

import { errorText, type NookApi } from "./api";
import { GENRES } from "./buecher";
import { Cover } from "./BuecherRueckblick";
import { notify } from "./meldungen";
import type { BookHit } from "./types";
import { fresh, STEPS } from "./willkommen";

type Step = "lese" | "genres" | "raster" | "herzen";
const NOW = new Date().getFullYear();
/** Jahre fürs Rad: 0 = „Früher“ (unbekannt), dann dieses Jahr rückwärts 30 Jahre */
const YEARS = [0, ...Array.from({ length: 30 }, (_, i) => NOW - i)];
const COLORS: Record<Step, string> = { lese: "#5B2C8F", genres: "#2C5B8F", raster: "#1d6b66", herzen: "#8F2C6B" };

/** Willkommens-Interview (Entwurf A): Was liest du gerade, Lieblingsgenres, Schon gelesen?, Wie fandest du sie? */
export function Willkommen({ api, onDone }: { api: NookApi; onDone: () => void }) {
  const [at, setAt] = useState(0);
  const [reading, setReading] = useState<BookHit[]>([]);
  const [genres, setGenres] = useState<string[]>([]);
  const [books, setBooks] = useState<BookHit[]>([]);
  const [next, setNext] = useState<number | null>(0); // Listenplatz für den nächsten Abruf, null = Liste zu Ende
  const [loading, setLoading] = useState(false);
  const [batch, setBatch] = useState(0); // geladene Pakete (30, 60, 99)
  const [read, setRead] = useState<Record<string, number | null>>({}); // googleId → Herzen (0 = abgebrochen, null = offen)
  const [years, setYears] = useState<Record<string, number>>({}); // googleId → Lesejahr, 0 = unbekannt („Früher“)
  const [pos, setPos] = useState(0); // Buch auf der Bewertungskarte
  const [saving, setSaving] = useState(false);

  const checked = books.filter((b) => b.googleId in read);
  const steps: Step[] = ["lese", "genres", "raster", ...(checked.length ? ["herzen" as const] : [])];
  const step = steps[at];
  const open = checked.filter((b) => read[b.googleId] === null).length;
  const card = checked[Math.min(pos, checked.length - 1)];

  const busy = useRef(false);
  /** Bis zu target Bücher im Raster. shortcut: was über target hinaus geladen wurde, fällt weg (Liste ist lang genug). */
  // Ein Knopfdruck = ein volles Paket: so lange abrufen, bis STEPS[batch] Bücher da sind oder die Liste endet
  const load = async (batch: number) => {
    if (busy.current) return;
    busy.current = true;
    setLoading(true);
    const target = STEPS[batch];
    let have = books;
    let at = next;
    try {
      while (at !== null && have.length < target) {
        const r = await api.welcomeBooks(genres, at, Math.min(40, target - have.length + reading.length));
        have = [...have, ...fresh(r.books, [...reading, ...have])].slice(0, target);
        at = r.next;
      }
      setBatch(batch + 1);
    } catch (err) {
      notify(errorText(err, "Bücher ließen sich nicht laden"), "e");
    } finally {
      setBooks(have);
      setNext(at);
      busy.current = false;
      setLoading(false);
    }
  };
  useEffect(() => {
    if (step === "raster" && !books.length) void load(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  const pickGenre = (g: string) => {
    setGenres(genres.includes(g) ? genres.filter((x) => x !== g) : [...genres, g]);
    // Andere Genres, andere Bücher: Raster neu
    setBooks([]);
    setNext(0);
    setBatch(0);
    setRead({});
  };

  const finish = async () => {
    setSaving(true);
    try {
      const gelesen = async (hit: BookHit, rating: number) => {
        const b = await api.addBook(hit, "merk");
        await api.updateBook(b.id, { status: "gelesen", rating, year: years[hit.googleId] ?? 0 });
      };
      await Promise.all([...reading.map((h) => api.addBook(h, "lese")), ...checked.map((b) => gelesen(b, read[b.googleId] ?? 0))]);
      onDone();
    } catch (err) {
      notify(errorText(err, "Speichern ging nicht, versuch es noch mal"), "e");
      setSaving(false);
    }
  };

  return (
    <div className="welcome" style={{ "--bg": COLORS[step] } as React.CSSProperties}>
      <div className="welcome-dots">
        {steps.map((s, i) => (
          <i key={s} className={i <= at ? "on" : ""} />
        ))}
      </div>
      <div className="welcome-nav">
        {at > 0 ? (
          <button type="button" className="welcome-link" onClick={() => setAt(at - 1)} aria-label="Zurück">
            <i className="bi bi-arrow-left" />
          </button>
        ) : (
          <span />
        )}
        <button type="button" className="welcome-link" onClick={onDone}>
          Überspringen
        </button>
      </div>
      <p className="welcome-kick">Schritt {at + 1}</p>

      {step === "lese" && (
        <>
          <h1 className="welcome-title">Was liest du gerade?</h1>
          <Search api={api} picked={reading} setPicked={setReading} />
          <div className="welcome-foot">
            <button type="button" className="btn primary" onClick={() => setAt(1)}>
              {reading.length ? `Weiter mit ${reading.length}` : "Gerade nichts"}
            </button>
          </div>
        </>
      )}

      {step === "genres" && (
        <>
          <h1 className="welcome-title">Deine Lieblings&shy;genres</h1>
          <div className="welcome-genres">
            {GENRES.map((g) => (
              <button key={g} type="button" className={`welcome-genre${genres.includes(g) ? " sel" : ""}`} aria-pressed={genres.includes(g)} onClick={() => pickGenre(g)}>
                {g}
              </button>
            ))}
          </div>
          <div className="welcome-foot">
            <button type="button" className="btn primary" disabled={!genres.length} onClick={() => setAt(2)}>
              Weiter
            </button>
          </div>
        </>
      )}

      {step === "raster" && (
        <>
          <h1 className="welcome-title">Schon gelesen?</h1>
          <p className="muted">Tipp alle an, die du gelesen hast</p>
          <div className="welcome-grid">
            {books.map((b) => (
              <button
                key={b.googleId}
                type="button"
                className={`welcome-book${b.googleId in read ? " on" : ""}`}
                aria-pressed={b.googleId in read}
                aria-label={b.title}
                onClick={() => {
                  const { [b.googleId]: had, ...rest } = read;
                  setRead(had === undefined ? { ...read, [b.googleId]: null } : rest);
                }}
              >
                <Cover src={b.cover} title={b.title} className="welcome-cover" />
                {b.googleId in read && (
                  <span className="welcome-check">
                    <i className="bi bi-check-lg" />
                  </span>
                )}
              </button>
            ))}
          </div>
          {loading && <p className="muted center">Bücher werden gesucht …</p>}
          {!loading && batch < STEPS.length && next !== null && (
            <button type="button" className="welcome-more" onClick={() => void load(batch)}>
              Mehr Bücher
            </button>
          )}
          <div className="welcome-foot">
            {checked.length > 0 && <span className="welcome-count">{checked.length}</span>}
            <button type="button" className="btn primary" disabled={saving || loading} onClick={() => (checked.length ? (setPos(0), setAt(3)) : void finish())}>
              {checked.length ? "Weiter" : "Fertig"}
            </button>
          </div>
        </>
      )}

      {step === "herzen" && card && (
        <>
          <h1 className="welcome-title">Wie fandest du sie?</h1>
          <div className="welcome-card">
            <Cover src={card.cover} title={card.title} className="welcome-card-cover" eager />
            <b>
              Buch {pos + 1} von {checked.length}
            </b>
            <div className="welcome-hearts">
              {[1, 2, 3].map((n) => (
                <button key={n} type="button" aria-label={`${n} Herzen`} onClick={() => setRead({ ...read, [card.googleId]: n })}>
                  <i className={`bi ${n <= (read[card.googleId] ?? 0) ? "bi-heart-fill on" : "bi-heart"}`} />
                </button>
              ))}
            </div>
            <button type="button" className={`welcome-abort${read[card.googleId] === 0 ? " on" : ""}`} onClick={() => setRead({ ...read, [card.googleId]: 0 })}>
              Abgebrochen
            </button>
            <span className="muted">Wann gelesen?</span>
            <div className="welcome-years">
              {YEARS.map((y) => (
                <button key={y} type="button" className={(years[card.googleId] ?? 0) === y ? "sel" : ""} onClick={() => setYears({ ...years, [card.googleId]: y })}>
                  {y || "Früher"}
                </button>
              ))}
            </div>
            <small className="muted">wischen · ohne Jahr = Früher</small>
          </div>
          <div className="welcome-mini">
            {checked.map((b, i) => (
              <button key={b.googleId} type="button" aria-label={b.title} className={`${i === pos ? "here" : ""}${read[b.googleId] !== null ? " done" : ""}`} onClick={() => setPos(i)}>
                <Cover src={b.cover} title={b.title} className="welcome-mini-cover" />
              </button>
            ))}
          </div>
          <div className="welcome-foot">
            <button
              type="button"
              className="btn primary"
              disabled={saving || read[card.googleId] === null || (pos === checked.length - 1 && open > 0)}
              onClick={() => (pos < checked.length - 1 ? setPos(pos + 1) : void finish())}
            >
              {saving ? "Speichert …" : read[card.googleId] === null ? "Erst Herzen vergeben" : pos < checked.length - 1 ? "Nächstes Buch" : open ? `Noch ${open} bewerten` : "Fertig"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}

/** Buchsuche, mehrere Treffer anhakbar. */
function Search({ api, picked, setPicked }: { api: NookApi; picked: BookHit[]; setPicked: (h: BookHit[]) => void }) {
  const [q, setQ] = useState("");
  const [found, setFound] = useState<BookHit[] | null | "error">(null);
  const search = (e: React.FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    setFound(null);
    api.searchBooks(q.trim()).then(setFound, () => setFound("error"));
  };
  const on = (h: BookHit) => picked.some((p) => p.googleId === h.googleId);
  const list = Array.isArray(found) ? [...picked, ...found.slice(0, 8).filter((h) => !on(h))] : picked;
  return (
    <>
      <form className="welcome-search" onSubmit={search}>
        <input type="search" autoComplete="off" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Titel oder Autor:in" enterKeyHint="search" aria-label="Buch suchen" />
        <button className="icon-btn" aria-label="Suchen">
          <i className="bi bi-search" />
        </button>
      </form>
      {found === "error" && <p className="muted">Die Suche ging gerade nicht.</p>}
      <div className="welcome-rates">
        {list.map((h) => (
          <button key={h.googleId} type="button" className={`welcome-rate${on(h) ? " sel" : ""}`} aria-pressed={on(h)} onClick={() => setPicked(on(h) ? picked.filter((p) => p.googleId !== h.googleId) : [...picked, h])}>
            <Cover src={h.cover} title={h.title} className="welcome-rate-cover" />
            <span className="welcome-hit">
              <b>{h.title}</b>
              <small>{h.author}</small>
            </span>
            {on(h) && (
              <span className="welcome-check welcome-check-row">
                <i className="bi bi-check-lg" />
              </span>
            )}
          </button>
        ))}
      </div>
    </>
  );
}
