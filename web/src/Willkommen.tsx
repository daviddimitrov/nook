import { useEffect, useState } from "react";

import { errorText, type NookApi } from "./api";
import { GENRES } from "./buecher";
import { Cover } from "./BuecherRueckblick";
import { notify } from "./meldungen";
import type { BookHit } from "./types";
import { closeWelcome, path, topGenres, type Question } from "./willkommen";

type Step = Question | "lese" | "liebling" | "genres" | "raster" | "herzen";
const COLORS = ["#5B2C8F", "#8F2C6B", "#2C5B8F", "#1d6b66", "#7a3d1e", "#3d2c8f"];

/** Willkommens-Interview (Entwurf C „Bühne“): einmal direkt nach dem Registrieren. */
export function Willkommen({ api, onDone }: { api: NookApi; onDone: () => void }) {
  const [answers, setAnswers] = useState<Record<string, number[]>>({});
  const [at, setAt] = useState(0);
  const [reading, setReading] = useState<BookHit | null>(null);
  const [fav, setFav] = useState<BookHit | null>(null);
  const [genres, setGenres] = useState<string[] | null>(null);
  const [books, setBooks] = useState<BookHit[] | null | "error">(null);
  const [read, setRead] = useState<Record<string, number>>({}); // googleId → Herzen (0 = abgebrochen)
  const [saving, setSaving] = useState(false);

  const qs = path(answers);
  const wann = qs.findIndex((q) => q.id === "wann") + 1;
  const steps: Step[] = [...qs.slice(0, wann), "lese", ...qs.slice(wann), "liebling", "genres", "raster", ...(Object.keys(read).length ? ["herzen" as const] : [])];
  const step = steps[at];
  const next = () => setAt((a) => Math.min(a + 1, steps.length - 1));

  // Genres erst beim Erreichen vorauswählen, damit sie zu allen Antworten passen
  useEffect(() => {
    if (step === "genres" && genres === null) setGenres(topGenres(answers));
    if (step === "raster" && books === null && genres?.length) api.welcomeBooks(genres).then(setBooks, () => setBooks("error"));
  }, [step, genres, books, answers, api]);

  const skip = () => {
    closeWelcome();
    onDone();
  };
  const finish = async () => {
    setSaving(true);
    try {
      const gelesen = async (hit: BookHit, rating: number) => {
        const b = await api.addBook(hit, "merk");
        await api.updateBook(b.id, { status: "gelesen", rating, year: 0 });
      };
      const list = Array.isArray(books) ? books : [];
      await Promise.all([
        ...(reading ? [api.addBook(reading, "lese")] : []),
        ...(fav ? [gelesen(fav, 3)] : []),
        ...list.filter((b) => b.googleId in read && b.googleId !== fav?.googleId).map((b) => gelesen(b, read[b.googleId])),
      ]);
      closeWelcome();
      onDone();
    } catch (err) {
      notify(errorText(err, "Speichern ging nicht, versuch es noch mal"), "e");
      setSaving(false);
    }
  };

  const choose = (q: Question, i: number) => {
    if (q.multi) {
      const had = answers[q.id] ?? [];
      return setAnswers({ ...answers, [q.id]: had.includes(i) ? had.filter((x) => x !== i) : [...had, i] });
    }
    setAnswers({ ...answers, [q.id]: [i] });
    next();
  };

  const nr = typeof step === "object" ? qs.indexOf(step) + 1 : 0;
  return (
    <div className="welcome" style={{ "--bg": COLORS[at % COLORS.length] } as React.CSSProperties}>
      <div className="welcome-dots">
        {steps.map((_, i) => (
          <i key={i} className={i <= at ? "on" : ""} />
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
        <button type="button" className="welcome-link" onClick={skip}>
          Überspringen
        </button>
      </div>

      {typeof step === "object" && (
        <>
          <p className="welcome-kick">{nr <= 3 ? "Wer bist du?" : `Frage ${nr}`}</p>
          <h1 className="welcome-title">{step.title}</h1>
          {step.pair ? (
            <div className="welcome-split">
              {step.options.map((o, i) => (
                <button key={o.text} type="button" className={`welcome-half${answers[step.id]?.includes(i) ? " sel" : ""}`} onClick={() => choose(step, i)}>
                  <i className={`bi ${o.icon}`} />
                  <b>{o.text}</b>
                </button>
              ))}
            </div>
          ) : (
            <div className="welcome-pills">
              {step.options.map((o, i) => (
                <button key={o.text} type="button" className={`welcome-pill${answers[step.id]?.includes(i) ? " sel" : ""}`} onClick={() => choose(step, i)}>
                  <i className={`bi ${o.icon}`} />
                  {o.text}
                </button>
              ))}
            </div>
          )}
          {step.multi && (
            <button type="button" className="btn primary welcome-go" disabled={!answers[step.id]?.length} onClick={next}>
              Weiter
            </button>
          )}
        </>
      )}

      {step === "lese" && <Search api={api} kick="Wer bist du?" title="Was liest du gerade?" none="Gerade nichts" hit={reading} setHit={setReading} onNext={next} />}
      {step === "liebling" && <Search api={api} kick="Fast geschafft" title="Dein Lieblingsbuch aller Zeiten?" none="Keins, weiter" hit={fav} setHit={setFav} onNext={next} />}

      {step === "genres" && genres && (
        <>
          <p className="welcome-kick">Deine Welten</p>
          <h1 className="welcome-title">Das liest du gern</h1>
          <p className="muted">Vorausgewählt aus deinen Antworten. Tipp zum Ändern.</p>
          <div className="welcome-genres">
            {GENRES.map((g) => (
              <button key={g} type="button" className={`welcome-genre${genres.includes(g) ? " sel" : ""}`} onClick={() => (setGenres(genres.includes(g) ? genres.filter((x) => x !== g) : [...genres, g]), setBooks(null))}>
                {genres.includes(g) && <i className="bi bi-check-lg" />} {g}
              </button>
            ))}
          </div>
          <button type="button" className="btn primary welcome-go" disabled={!genres.length} onClick={next}>
            Weiter
          </button>
        </>
      )}

      {step === "raster" && (
        <>
          <p className="welcome-kick">Fast geschafft</p>
          <h1 className="welcome-title">Schon gelesen?</h1>
          <p className="muted">Tipp alles an, was du gelesen hast.</p>
          {books === null && <p className="muted">Bücher werden gesucht …</p>}
          {books === "error" && <p className="muted">Die Bücher ließen sich gerade nicht laden.</p>}
          {Array.isArray(books) && (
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
                    setRead(had === undefined ? { ...read, [b.googleId]: 2 } : rest);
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
          )}
          <div className="welcome-foot">
            {Object.keys(read).length > 0 && <span className="welcome-count">{Object.keys(read).length}</span>}
            <button type="button" className="btn primary" disabled={saving} onClick={() => (Object.keys(read).length ? next() : void finish())}>
              {Object.keys(read).length ? "Weiter" : "Fertig"}
            </button>
          </div>
        </>
      )}

      {step === "herzen" && Array.isArray(books) && (
        <>
          <p className="welcome-kick">Zum Schluss</p>
          <h1 className="welcome-title">Wie fandest du sie?</h1>
          <div className="welcome-rates">
            {books
              .filter((b) => b.googleId in read)
              .map((b) => (
                <div key={b.googleId} className="welcome-rate">
                  <Cover src={b.cover} title={b.title} className="welcome-rate-cover" />
                  <div className="welcome-hearts">
                    {[1, 2, 3].map((n) => (
                      <button key={n} type="button" aria-label={`${n} Herzen`} onClick={() => setRead({ ...read, [b.googleId]: n })}>
                        <i className={`bi ${n <= read[b.googleId] ? "bi-heart-fill on" : "bi-heart"}`} />
                      </button>
                    ))}
                    <button type="button" className={`welcome-abort${read[b.googleId] === 0 ? " on" : ""}`} onClick={() => setRead({ ...read, [b.googleId]: 0 })}>
                      Abgebrochen
                    </button>
                  </div>
                </div>
              ))}
          </div>
          <div className="welcome-foot">
            <button type="button" className="btn primary" disabled={saving} onClick={() => void finish()}>
              {saving ? "Speichert …" : "Fertig"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}

/** Buchsuche mit einem Treffer zum Antippen. */
function Search(props: { api: NookApi; kick: string; title: string; none: string; hit: BookHit | null; setHit: (h: BookHit | null) => void; onNext: () => void }) {
  const { api, kick, title, none, hit, setHit, onNext } = props;
  const [q, setQ] = useState("");
  const [found, setFound] = useState<BookHit[] | null | "error">(null);
  const search = (e: React.FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    setFound(null);
    api.searchBooks(q.trim()).then(setFound, () => setFound("error"));
  };
  return (
    <>
      <p className="welcome-kick">{kick}</p>
      <h1 className="welcome-title">{title}</h1>
      <form className="welcome-search" onSubmit={search}>
        <input type="search" autoComplete="off" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Titel oder Autor:in" enterKeyHint="search" />
        <button className="icon-btn" aria-label="Suchen">
          <i className="bi bi-search" />
        </button>
      </form>
      {found === "error" && <p className="muted">Die Suche ging gerade nicht.</p>}
      <div className="welcome-rates">
        {(hit && !Array.isArray(found) ? [hit] : Array.isArray(found) ? found.slice(0, 6) : []).map((h) => (
          <button key={h.googleId} type="button" className={`welcome-rate${hit?.googleId === h.googleId ? " sel" : ""}`} onClick={() => setHit(hit?.googleId === h.googleId ? null : h)}>
            <Cover src={h.cover} title={h.title} className="welcome-rate-cover" />
            <span className="welcome-hit">
              <b>{h.title}</b>
              <small>{h.author}</small>
            </span>
          </button>
        ))}
      </div>
      <div className="welcome-foot">
        <button type="button" className="btn primary" onClick={onNext}>
          {hit ? "Weiter" : none}
        </button>
      </div>
    </>
  );
}
