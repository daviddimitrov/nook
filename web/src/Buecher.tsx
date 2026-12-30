import { createPortal } from "react-dom";
import { useEffect, useRef, useState, type CSSProperties } from "react";

import { ask, milestone, notify } from "./meldungen";
import { cache, errorText, type BookPatch, type NookApi } from "./api";
import { Avatar, gross } from "./Avatar";
import { Blasen } from "./Blasen";
import { Notizen } from "./Notizen";
import { KiStern } from "./Empfehlungen";
import { reducedMotion } from "./motion";
import { BOOKS_CHANGED, RATE_BOOK, takeRate } from "./poll";
import { closedYear, countdown, daysText, GENRES, genreChoices, favoriteWriters, lifetime, sameBook, durationText, neighborYear, publishedText, readHours, readings, reviewYear, shelves, sinceText, suggestions, swipeDir, unrated, wishlist, yearKing, yearReview, type BookYear } from "./buecher";
import { AutorenReihe } from "./Autoren";
import { BuecherRueckblick, Cover } from "./BuecherRueckblick";
import { Klappentext } from "./Klappentext";
import { Scanner } from "./Scan";
import { StarList, Stars, STUFEN } from "./Sterne";
import { ShareSheet } from "./Teilen";
import type { Book, BookHit, FriendRating } from "./types";

/** Pille unten auf dem Cover: noch mal gelesen, ab der 3. Lesung mit Anzahl. */
function Again({ n }: { n?: number }) {
  if (!n || n < 2) return null;
  return (
    <span className="again-pill" aria-label={`${n}. Lesung`}>
      <i className="bi bi-arrow-repeat" />
      {n > 2 && `${n}×`}
    </span>
  );
}
/** Text unten im Cover mit großer Zahl: Lesetage oder Countdown bis zum Erscheinen. */
function CoverDays({ text }: { text: string }) {
  return <span className="cover-days">{text.split(/(\d+)/).map((t, i) => (i % 2 ? <b key={i}>{t}</b> : t.trim() && <span key={i}>{t.trim()}</span>))}</span>;
}
/** Ab so vielen bald erscheinenden Büchern wird gestapelt. */
const STACK_MIN = 2;

/** Merkliste zum Wischen. Bald Erscheinendes liegt als Stapel vorn, das nächste oben: Tipp fächert auf, der runde Knopf dahinter wieder zu. */
function WishStrip({ wish, open, setOpen, onPick }: { wish: Book[]; open: boolean; setOpen: (open: boolean) => void; onPick: (b: Book) => void }) {
  const strip = useRef<HTMLDivElement>(null);
  const soonCount = wish.filter((b) => countdown(b.published)).length; // stehen vorn, siehe wishlist()
  const stacked = soonCount >= STACK_MIN && !open;
  const mini = (b: Book, i: number) => {
    const soon = countdown(b.published);
    const under = stacked && !!soon && i > 0;
    const label = stacked && soon ? `${soonCount} bald erscheinende Bücher auffächern` : `${b.title} öffnen${soon ? `, ${publishedText(b.published)}` : ""}`;
    return (
      <div key={b.id} className={`book-mini${soon ? " soon" : ""}`} style={soon ? ({ "--i": Math.min(i, 3), zIndex: soonCount - i } as CSSProperties) : undefined}>
        <button type="button" className="book-mini-cover" aria-label={label} aria-hidden={under || undefined} tabIndex={under ? -1 : undefined} onClick={() => (stacked && soon ? setOpen(true) : onPick(b))}>
          <Cover src={b.cover} title={b.title} eager />
          {soon && <CoverDays text={soon} />}
        </button>
      </div>
    );
  };
  return (
    <div ref={strip} className={`book-strip${stacked ? " stacked" : ""}`}>
      {wish.slice(0, soonCount).map(mini)}
      {soonCount >= STACK_MIN && open && (
        <button
          type="button"
          className="stack-close"
          aria-label="Bald erscheinende Bücher zufächern"
          onClick={() => {
            setOpen(false);
            strip.current?.scrollTo({ left: 0, behavior: reducedMotion() ? "auto" : "smooth" });
          }}
        >
          <i className="bi bi-chevron-bar-left" />
        </button>
      )}
      {wish.slice(soonCount).map(mini)}
    </div>
  );
}
import "./buecher.css";

const BOOKS = "books";
const SEEN_KEY = "nook.rueckblick-gesehen";
const NEW_KEY = "nook.neu-bewerten-zu";

/** Karte „So fanden es deine Freunde“ */
function FriendList({ list }: { list: FriendRating[] }) {
  return (
    <div className="friend-ratings" aria-label="So fanden es deine Freunde">
      <div className="their-label">So fanden es deine Freunde</div>
      {list.map((f) => (
        <div key={f.id} className="friend-rating">
          <Avatar id={f.avatar} size="xs" />
          <span>{gross(f.name)}</span>
          {f.rating ? <Stars rating={f.rating} /> : <span className="muted">abgebrochen</span>}
        </div>
      ))}
    </div>
  );
}

/** Auf der Buchseite; nichts, solange kein Freund bewertet hat. Lädt neu, wenn sich meine Bewertung ändert. */
function FriendRatings({ api, bookId, rating }: { api: NookApi; bookId: string; rating: number | null | undefined }) {
  const [list, setList] = useState<FriendRating[]>([]);
  useEffect(() => {
    let live = true;
    api.bookFriends(bookId).then((l) => live && setList(l)).catch(() => live && setList([]));
    return () => {
      live = false;
    };
  }, [api, bookId, rating]);
  return list.length ? <FriendList list={list} /> : null;
}

/** Bücher: Lese ich gerade, Merkliste, Regal nach Sternen. Suche über DNB und Open Library. */
type YearView = number | "alle" | "frueher" | null;
const yearOfHash = (): YearView => {
  const m = /^#jahr-(\d{4}|alle|frueher)$/.exec(window.location.hash);
  return m ? (m[1] === "alle" || m[1] === "frueher" ? m[1] : Number(m[1])) : null;
};
/** Auswahl fürs Lesejahr: die letzten 40 Jahre, 0 = unbekannt (steht dann unter „Früher“). */
const YEAR_OPTIONS = [...Array.from({ length: 40 }, (_, i) => new Date().getFullYear() - i), 0];

/** onOpen: wie viele alte Bücher noch auf Sterne warten (für den Menüpunkt). */
export function Buecher({ api, onOpen }: { api: NookApi; onOpen: (n: number) => void }) {
  const [items, setItems] = useState<Book[] | null>(() => cache.get<Book[]>(BOOKS));
  const waiting = unrated(items ?? []);
  useEffect(() => onOpen(waiting.length), [onOpen, waiting.length]);
  const [newsClosed, setNewsClosed] = useState(() => localStorage.getItem(NEW_KEY) !== null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<BookHit[] | "error" | null>(null);
  const [rate, setRateBook] = useState<Book | null>(null);
  const [covers, setCovers] = useState<BookHit[] | "loading" | "error" | null>(null);
  const [edit, setEdit] = useState<"rate" | "dur" | "pages" | "year" | null>(null);
  const [genreOpen, setGenreOpen] = useState<{ id: string; all: boolean } | null>(null); // aufgeklappte Genre-Wahl je Buch
  // Gelesenes nachtragen: Lesejahr und Tage wählen, bevor die Sterne es speichern
  const [late, setLate] = useState<{ year: number; days: string } | null>(null);
  // Buch-Menü ist eine eigene Seite (#buch-<id>), damit Zurück-Taste und Wischen-Zurück sie schließen
  const libScroll = useRef(0);
  const reset = (b: Book | null) => {
    setRateBook(b);
    setCovers(null);
    setEdit(null);
    setLate(null);
  };
  const setRate = (b: Book | null) => {
    reset(b);
    const onPage = window.location.hash.startsWith("#buch-");
    if (b && !onPage) {
      libScroll.current = window.scrollY;
      window.location.hash = `#buch-${b.id}`;
      window.scrollTo(0, 0);
    } else if (!b && onPage) window.history.back();
  };
  useEffect(() => {
    // Neu geladen mit #buch-…: ohne Buch im Speicher zurück zur Startseite
    if (window.location.hash.startsWith("#buch-")) window.history.replaceState(null, "", window.location.pathname);
    const onHash = () => {
      if (window.location.hash.startsWith("#buch-")) return;
      reset(null);
      requestAnimationFrame(() => window.scrollTo(0, libScroll.current));
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  // Andere Ausgaben desselben Buchs zur Auswahl, falls das automatische Cover falsch ist
  const findCovers = (b: Book) => {
    setCovers("loading");
    api
      .searchBooks(`${b.title} ${b.author}`, true)
      .then((hits) => setCovers(hits.filter((h) => h.cover)))
      .catch(() => setCovers("error"));
  };
  // Startseite (null) oder Unterseite eines Lesejahrs
  // im Hash (#jahr-2025), damit die Zurück-Taste des Handys vom Jahr zur Startseite führt
  const [fanned, setFanned] = useState(false); // Stapel in der Merkliste offen, bleibt es auch nach dem Öffnen eines Buchs
  const [year, setYearState] = useState<YearView>(yearOfHash);
  useEffect(() => {
    const onHash = () => setYearState(yearOfHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const setYear = (y: YearView) => {
    window.location.hash = y === null ? "#" : `#jahr-${y}`;
    window.scrollTo(0, 0);
  };
  const [menu, setMenu] = useState(false);
  // Slot gehört dem Eltern-Element und existiert erst nach dem ersten Render, sonst klebt die Jahreswahl links unter dem Burger
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setSlot(document.getElementById("topbar-slot")), []);
  const swipe = useRef<{ x: number; y: number } | null>(null);
  const [story, setStory] = useState<BookYear | null>(null);
  // Jahr, dessen Rückblick schon geöffnet wurde: dann keine Neu-Blase mehr (je Gerät)
  const [seen, setSeen] = useState(() => Number(localStorage.getItem(SEEN_KEY)));
  // Buch an Freunde teilen (Auswahl zum Anhaken)
  const [sharing, setSharing] = useState<Book | null>(null);
  const searchSeq = useRef(0);
  // Suchergebnisse sind eine eigene Seite (#suche), beim Tippen kommen nur Vorschläge (Titel, Autor:innen)
  const [searched, setSearched] = useState<string | null>(null);
  const [found, setFound] = useState<BookHit[] | "error" | null>(null);
  const lastSearch = useRef("");
  // Blättern: nächste Google-Seite nachladen, wenn das Listenende sichtbar wird
  const page = useRef(0);
  const [more, setMore] = useState(false);
  const [detail, setDetail] = useState<BookHit | null>(null);
  const [scan, setScan] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (window.location.hash === "#suche") window.history.replaceState(null, "", window.location.pathname);
    const onHash = () => {
      if (window.location.hash === "#suche" || window.location.hash.startsWith("#buch-")) return;
      setSearched(null);
      setQuery("");
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  // q: was Google bekommt (bei Autor:innen inauthor:"…", dann nur deren Werke, bekannteste zuerst)
  const openSearch = (text: string, q = text) => {
    const t = text.trim();
    if (t.length < 2) return;
    (document.activeElement as HTMLElement | null)?.blur(); // Tastatur zu
    lastSearch.current = q;
    setQuery(t);
    setSearched(t);
    setResults(null);
    setFound(null);
    page.current = 0;
    setMore(true);
    if (window.location.hash !== "#suche") window.location.hash = "#suche";
    window.scrollTo(0, 0);
    api
      .searchBooks(q)
      .then((r) => lastSearch.current === q && setFound(r))
      .catch(() => lastSearch.current === q && setFound("error"));
  };
  const loadMore = () => {
    const q = lastSearch.current;
    const next = page.current + 1;
    page.current = next;
    api
      .searchBooks(q, false, next)
      .then((r) => {
        if (lastSearch.current !== q) return;
        setFound((old) => {
          if (!Array.isArray(old)) return old;
          const have = new Set(old.map((h) => `${h.googleId}|${h.title.toLowerCase()}|${h.author.toLowerCase()}`));
          const fresh = r.filter((h) => !have.has(`${h.googleId}|${h.title.toLowerCase()}|${h.author.toLowerCase()}`));
          setMore(next < 10 && r.length > 0);
          return [...old, ...fresh];
        });
      })
      .catch(() => lastSearch.current === q && setMore(false));
  };
  // shortcut: Ende nach leerer Seite oder Seite 10 (Google liefert ohnehin kaum mehr)
  useEffect(() => {
    const el = endRef.current;
    if (!el || !more || !Array.isArray(found)) return;
    const io = new IntersectionObserver((e) => e[0].isIntersecting && (io.disconnect(), loadMore()), { rootMargin: "300px" });
    io.observe(el);
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [found, more]);
  const closeSearch = () => {
    setDetail(null);
    setQuery("");
    setResults(null);
    if (window.location.hash === "#suche") window.history.back();
  };

  const keep = (list: Book[]) => {
    setItems(list);
    cache.set(BOOKS, list);
  };
  const load = () => {
    api
      .books()
      .then(keep)
      .catch(() => undefined);
  };

  useEffect(() => {
    load();
    window.addEventListener(BOOKS_CHANGED, load);
    // Neuerscheinungen: im Hintergrund offene App zeigt die Blase beim Zurückkehren oder mit der Mitteilung
    const back = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", back);
    navigator.serviceWorker?.addEventListener("message", back);
    return () => {
      window.removeEventListener(BOOKS_CHANGED, load);
      document.removeEventListener("visibilitychange", back);
      navigator.serviceWorker?.removeEventListener("message", back);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);

  // Schon gelesen (auch andere Ausgabe, gleicher Titel + Autor): Suche bietet „Noch mal lesen“ an
  const readBefore = (hit: BookHit) => (items ?? []).find((b) => b.status === "gelesen" && sameBook(b, hit));

  // Suche mit kurzer Pause nach dem Tippen; ältere Antworten werden verworfen
  useEffect(() => {
    const q = query.trim();
    const seq = ++searchSeq.current;
    if (q.length < 2 || q === searched) {
      setResults(null);
      return;
    }
    const timer = setTimeout(() => {
      api
        .searchBooks(q)
        .then((r) => seq === searchSeq.current && setResults(r))
        .catch((e: unknown) => {
          if (seq !== searchSeq.current) return;
          setResults("error");
          const text = errorText(e, "");
          if (text) notify(text, "e");
        });
    }, 300);
    return () => clearTimeout(timer);
  }, [api, query, searched]);

  const add = (hit: BookHit, status: "merk" | "lese") => {
    closeSearch();
    api
      .addBook(hit, status)
      .then((b) => {
        keep([...(items ?? []).filter((x) => x.id !== b.id), b]);
        notify(status === "lese" ? "Viel Spaß beim Lesen" : "Gemerkt");
      })
      .catch((e: unknown) => notify(errorText(e, "Hinzufügen hat nicht geklappt."), "e"));
  };

  // Aus der Suche als gelesen nachtragen: erst merken, dann gleich bewerten, Cover zur Auswahl
  const addRead = (hit: BookHit) => {
    closeSearch();
    api
      .addBook(hit, "merk")
      .then((b) => {
        keep([...(items ?? []).filter((x) => x.id !== b.id), b]);
        setRate(b);
        setEdit("rate");
        setLate({ year: 0, days: "" });
      })
      .catch((e: unknown) => notify(errorText(e, "Hinzufügen hat nicht geklappt."), "e"));
  };

  // „Habe ich gelesen“ bei einem Freundesbuch: Buchseite mit den Sternen öffnen, wie nach der Suche
  useEffect(() => {
    const open = () => {
      const id = takeRate();
      const list = cache.get<Book[]>(BOOKS) ?? [];
      const b = list.find((x) => x.id === id);
      if (!b) return;
      setItems(list);
      setRate(b);
      setEdit("rate");
      // Laufende Lektüre endet heute, alles andere wird nachgetragen
      if (b.status !== "lese") setLate({ year: 0, days: "" });
    };
    const first = setTimeout(open); // nach den Mount-Effekten, die die Adresse aufräumen
    window.addEventListener(RATE_BOOK, open);
    return () => {
      clearTimeout(first);
      window.removeEventListener(RATE_BOOK, open);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // stay: Dialog bleibt offen (Start/Ende bearbeiten)
  const change = (b: Book, patch: BookPatch, stay = false) => {
    if (stay) setRateBook({ ...b, ...patch });
    else setRate(null);
    keep((items ?? []).map((x) => (x.id === b.id ? { ...x, ...patch } : x)));
    api
      .updateBook(b.id, patch)
      .then((saved) => keep((cache.get<Book[]>(BOOKS) ?? []).map((x) => (x.id === saved.id ? saved : x))))
      .catch(() => {
        notify("Konnte nicht gespeichert werden", "e");
        load();
      });
    feedback(b, patch);
  };

  // Laserschrift je Ereignis (Davids Texte 14.1 bis 14.17)
  const feedback = (b: Book, patch: BookPatch) => {
    if (patch.status === "gelesen" && patch.rating !== undefined) {
      const was = b.status === "gelesen";
      const y = patch.year ?? b.year ?? new Date().getFullYear();
      const count = (items ?? []).filter((x) => x.id !== b.id && x.status === "gelesen" && x.year === y).length + 1;
      if (!was && y && milestone(count)) notify(`${count} Bücher dieses Jahr`);
      else notify(late !== null ? "Wieder eins geschafft" : "Fertig gelesen");
    } else if (patch.status === "merk") notify("Pausiert");
    else if (patch.status === "lese") notify(b.started ? "Weiter geht's" : "Viel Spaß beim Lesen");
    else if ("cover" in patch || "genre" in patch || "year" in patch) notify("Gespeichert");
  };

  const readAgain = (b: Book) => {
    setRate(null);
    closeSearch();
    api
      .updateBook(b.id, { again: true })
      .then((saved) => {
        keep((cache.get<Book[]>(BOOKS) ?? []).map((x) => (x.id === saved.id ? saved : x)));
        notify("Viel Spaß beim Lesen");
      })
      .catch(() => notify("Konnte nicht gespeichert werden", "e"));
  };

  // Buch des Jahres: Krone wandert innerhalb des Lesejahrs (auch auf eine frühere Lesung, daher year)
  const crown = (b: Book) => {
    keep((items ?? []).map((x) => (x.year === b.year ? { ...x, crown: x.id === b.id } : x)));
    api
      .updateBook(b.id, { crown: true, year: b.year ?? undefined })
      .then(load)
      .catch(() => {
        notify("Konnte nicht gespeichert werden", "e");
        load();
      });
  };
  // Regal und Rückblick zeigen Lesungen, das Menü immer das Buch selbst
  const open = (b: Book) => setRate((items ?? []).find((x) => x.id === b.id) ?? b);
  const allReads = readings(items ?? []);

  const remove = async (b: Book) => {
    if (!(await ask({ title: `${b.title} entfernen?`, text: "Bewertung, Lesejahr, Notizen und Zitate sind dann weg.", ok: "Entfernen" }))) return;
    setRate(null);
    keep((items ?? []).filter((x) => x.id !== b.id));
    notify("Entfernt");
    api.deleteBook(b.id).catch(() => {
      notify("Konnte nicht entfernt werden", "e");
      load();
    });
  };

  const reading = (items ?? []).filter((b) => b.status === "lese");
  const wish = wishlist(items ?? []);
  const released = wish.filter((b) => b.out);
  // Klappt erst mit „Cover tauschen“ auf: Kasten mit anderen Ausgaben, darunter „Cover entfernen“
  const coverPick = rate && covers && (
    <div className="cover-box">
      <div className="cover-pick">
        {covers === "loading" && <div className="empty">Cover werden gesucht …</div>}
        {covers === "error" && <div className="empty">Suche nicht erreichbar</div>}
        {Array.isArray(covers) && covers.length === 0 && <div className="empty">Keine Cover gefunden</div>}
        {Array.isArray(covers) &&
          covers.map((h) => (
            <button key={h.googleId} type="button" aria-label={`Cover von ${h.title}`} onClick={() => {
                setCovers(null);
                change(rate, { cover: h.cover }, late !== null);
              }}>
              <Cover src={h.cover} title={h.title} />
            </button>
          ))}
      </div>
      {rate.cover && (
        <button type="button" className="cover-remove" onClick={() => {
            setCovers(null);
            change(rate, { cover: null }, true);
          }}>
          Cover entfernen
        </button>
      )}
    </div>
  );
  const years = yearReview(allReads);
  const shown = years.find((y) => y.year === year);
  const januar = waiting.length ? undefined : years.find((y) => y.year === reviewYear() && y.books.length > 0);
  const markSeen = (y: BookYear) => {
    localStorage.setItem(SEEN_KEY, String(y.year));
    setSeen(y.year);
  };
  const yearList = years.map((y) => y.year);
  const alle = year === "alle";
  // Buch des Jahres: Krone aufs Cover im Regal, wie im Rückblick
  const king = shown ? yearKing(shown.books) : undefined;
  const isKing = (b: Book) => b.id === king?.id && b.year === king.year;
  const frueher = year === "frueher";
  // Gelesen ohne bekanntes Lesejahr
  const early = allReads.filter((b) => !b.year);
  const searchField = (
    <div className="media-search">
      <form
        className="quick"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          openSearch(query);
        }}
      >
        <i className="bi bi-search" />
        <input
          type="search"
          aria-label="Buch suchen"
          placeholder="Buch hinzufügen"
          autoComplete="off"
          enterKeyHint="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="button" className="info-btn scan-btn" aria-label="Buch scannen" onClick={() => setScan(true)}>
          <i className="bi bi-camera" />
        </button>
        {/* Leeres Feld schließt auch die Vorschläge */}
        {query && (
          <button type="button" className="info-btn search-clear" aria-label="Suche löschen" onClick={() => setQuery("")}>
            <i className="bi bi-x-circle-fill" />
          </button>
        )}
      </form>
      {results && (
        <div className="media-results">
          {results === "error" && <div className="empty">Suche nicht erreichbar</div>}
          {results !== "error" && results.length === 0 && <div className="empty">Nichts gefunden</div>}
          {results !== "error" &&
            suggestions(results, query).map((s) => (
              <button key={s.kind + s.text + s.author} type="button" className="media-result suggest" onClick={() => openSearch(s.text, s.kind === "autor" ? `inauthor:"${s.text}"` : s.text)}>
                <i className={`bi ${s.kind === "autor" ? "bi-person" : "bi-book"}`} />
                <span className="media-result-title">
                  {s.text}
                  {s.author && <span className="muted small"> · {s.author}</span>}
                </span>
              </button>
            ))}
        </div>
      )}
    </div>
  );
  const resultsPage = (
    <div className="search-page">
      <div className="search-page-head">
        <button type="button" className="icon-btn" aria-label="Zurück" onClick={closeSearch}>
          <i className="bi bi-arrow-left" />
        </button>
        {searchField}
      </div>
      {found === null && <div className="empty">Suche läuft …</div>}
      {found === "error" && <div className="empty">Suche nicht erreichbar</div>}
      {Array.isArray(found) && found.length === 0 && <div className="empty">Nichts gefunden</div>}
      {Array.isArray(found) &&
        found.map((r) => {
          const old = readBefore(r);
          return (
            <button type="button" key={r.googleId} className="search-hit" onClick={() => setDetail(r)}>
              <Cover src={r.cover} title={r.title} />
              <div className="search-hit-body">
                <div className="search-hit-title">{r.title}</div>
                <div className="muted small">
                  {r.author}
                  {r.published ? ` · ${r.published.slice(0, 4)}` : ""}
                </div>
                {old && (
                  <span className="read-before">
                    <i className="bi bi-arrow-repeat" /> schon gelesen {old.year ?? "früher"} {old.rating != null && <Stars rating={old.rating} />}
                  </span>
                )}
              </div>
            </button>
          );
        })}
      {Array.isArray(found) && more && <div ref={endRef} className="empty">Lädt mehr …</div>}
    </div>
  );
  const detailOld = detail ? readBefore(detail) : undefined;
  const detailSheet = detail && (
    <div className="rate-backdrop" onClick={() => setDetail(null)}>
      <div className="rate-sheet" role="dialog" aria-label={detail.title} onClick={(e) => e.stopPropagation()}>
        <button type="button" className="info-btn sheet-x" aria-label="Schließen" onClick={() => setDetail(null)}>
          <i className="bi bi-x-lg" />
        </button>
        <Cover src={detail.cover} title={detail.title} className="rate-cover" />
        <div className="rate-title">{detail.title}</div>
        <div className="muted small">
          {detail.author}
          {detail.published ? ` · ${detail.published.slice(0, 4)}` : ""}
        </div>
        {(detail.genre || detail.pages) && (
          <div className="ti-meta">
            {detail.genre && <span>{detail.genre}</span>}
            {detail.pages && <span>{detail.pages} Seiten</span>}
          </div>
        )}
        <Klappentext api={api} id={detail.googleId} title={detail.title} author={detail.author} fallback={detail.blurb} />
        {detailOld && (
          <span className="read-before">
            <i className="bi bi-arrow-repeat" /> schon gelesen {detailOld.year ?? "früher"} {detailOld.rating != null && <Stars rating={detailOld.rating} />}
          </span>
        )}
        <div className="ti-btns">
          {detailOld ? (
            <button type="button" className="chip-btn big" onClick={() => readAgain(detailOld)}>
              <i className="bi bi-arrow-repeat" /> Noch mal lesen
            </button>
          ) : (
            <>
              <button type="button" className="chip-btn big" onClick={() => add(detail, "lese")}>
                <i className="bi bi-book" /> Lese ich gerade
              </button>
              <button type="button" className="chip-btn big" onClick={() => addRead(detail)}>
                <i className="bi bi-check2-circle" /> Habe ich gelesen
              </button>
              <button type="button" className="chip-btn big" onClick={() => add(detail, "merk")}>
                <i className="bi bi-bookmark" /> Merkliste
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
  // Rückblick-Karte über dem Regal: vergangenes Jahr oder Lebenswerk; ruht, bis alle Bücher neu bewertet sind
  const review = shown && shown.year <= closedYear() ? shown : alle ? lifetime(allReads) : null;
  const favorites = alle && !waiting.length ? favoriteWriters(lifetime(allReads).books) : [];
  const reviewCard = review && waiting.length > 0 ? (
    <a className="news-card br-card" href="#neu-bewerten">
      <div className="news-fan">
        {waiting.slice(0, 3).map((b) => (
          <Cover key={b.id} src={b.cover} title={b.title} className="book-cover" />
        ))}
      </div>
      <div>
        <small className="br-card-tag">
          <i className="bi bi-star-fill" /> Neu bewerten
        </small>
        <b>{review.year ? `Jahresrückblick ${review.year}` : "Lebenswerk"}</b>
        <small>Kommt, sobald alle Bücher Sterne haben. {waiting.length === 1 ? "1 Buch wartet." : `${waiting.length} Bücher warten.`}</small>
      </div>
      <i className="bi bi-chevron-right br-card-go" />
    </a>
  ) : review && review.books.length > 0 && (
    <button type="button" className="news-card br-card" onClick={() => setStory(review)}>
      <div className="news-fan">
        {(review.highlights.length >= 3 ? review.highlights : review.books).slice(0, 3).map((b, i) => (
          <Cover key={i} src={b.cover} title={b.title} className="book-cover" />
        ))}
      </div>
      <div>
        <small className="br-card-tag">
          <i className="bi bi-stars" /> {review.year ? "Dein Lesejahr" : "Über alle Jahre"}
        </small>
        <b>{review.year ? `Jahresrückblick ${review.year}` : "Lebenswerk"}</b>
        <small>{review.read} {review.read === 1 ? "Buch" : "Bücher"} gelesen</small>
      </div>
      <i className="bi bi-chevron-right br-card-go" />
    </button>
  );
  const yearSwitch = (
    <div className={`year-switch${menu ? " open" : ""}`}>
      {menu && <button type="button" className="year-shade" aria-label="Menü schließen" onClick={() => setMenu(false)} />}
      <div className="year-drop">
        <button type="button" className="chip-btn year-btn" aria-expanded={menu} onClick={() => setMenu(!menu)}>
          {shown ? shown.year : alle ? "Alle Jahre" : frueher ? "Früher" : "Heute"} <i className={`bi ${menu ? "bi-chevron-up" : "bi-chevron-down"}`} />
        </button>
        {menu && (
          <div className="year-menu">
            {[{ key: "heute", value: null, label: "Heute", count: "" }, { key: "alle", value: "alle" as const, label: "Alle Jahre", count: "" }, ...years.map((y) => ({ key: String(y.year), value: y.year, label: String(y.year), count: `${y.read + y.open} Bücher` })), ...(early.length ? [{ key: "frueher", value: "frueher" as const, label: "Früher", count: `${early.length} Bücher` }] : [])].map((o) => (
              <button
                key={o.key}
                type="button"
                className={o.value === year ? "on" : ""}
                onClick={() => {
                  setMenu(false);
                  setYear(o.value);
                }}
              >
                <span>{o.label}</span>
                {o.count && <span className="muted">{o.count}</span>}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <section
      className="media books"
      onTouchStart={(e) => {
        swipe.current = { x: e.touches[0].clientX, y: e.touches[0].clientY };
      }}
      onTouchEnd={(e) => {
        const s0 = swipe.current;
        swipe.current = null;
        if (!s0 || !shown || rate || story) return;
        const dir = swipeDir(e.changedTouches[0].clientX - s0.x, e.changedTouches[0].clientY - s0.y);
        const next = dir && neighborYear(yearList, shown.year, dir);
        if (next) setYear(next);
      }}
    >
      {/* Jahreswahl sitzt immer oben rechts in der Kopfzeile */}
      {rate ? null : searched !== null ? resultsPage : slot ? createPortal(yearSwitch, slot) : null}
      {scan && createPortal(<Scanner api={api} paused={!!detail || !!rate} onHit={setDetail} onClose={() => setScan(false)} onTitle={() => { setScan(false); document.querySelector<HTMLInputElement>(".media-search input")?.focus(); }} />, document.body)}
      {rate ? null : detailSheet}
      {rate || searched !== null ? null : shown || alle || frueher ? (
        <>
          {reviewCard}
          {favorites.length > 0 && <AutorenReihe list={favorites} />}
          {shelves(alle ? (items ?? []) : frueher ? early : allReads.filter((b) => b.year === shown?.year), alle).map((s) => (
            <section key={s.name} className="shelf">
              <div className="section-head static">
                <span>{s.name}</span>
                {s.rating !== null && <Stars rating={s.rating} />}
                <span className="mono muted">{s.books.length}</span>
                <span className="rule" />
              </div>
              <div className="shelf-grid">
                {[...s.books].sort((a, c) => Number(isKing(c)) - Number(isKing(a))).map((b) => (
                  <button key={b.id} type="button" className={`shelf-book${isKing(b) ? " king" : ""}`} aria-label={`${b.title}${isKing(b) ? ", Buch des Jahres" : ""}${(b.n ?? 0) > 1 ? `, ${b.n}. Lesung` : ""} öffnen`} onClick={() => open(b)}>
                    <span className="again-wrap">
                      {isKing(b) && <i className="bi bi-award-fill br-crown" aria-label="Buch des Jahres" />}
                      <Cover src={b.cover} title={b.title} />
                      <Again n={b.n} />
                    </span>
                  </button>
                ))}
              </div>
            </section>
            ))}
        </>
      ) : (
        <>
          {searchField}

          {items?.length === 0 && <div className="empty">Noch keine Bücher. Oben nach einem Buch suchen.</div>}

          {waiting.length > 0 && !newsClosed && (
            <div className="news-card">
              <button
                type="button"
                className="news-x"
                aria-label="Schließen"
                onClick={() => {
                  localStorage.setItem(NEW_KEY, "1");
                  setNewsClosed(true);
                }}
              >
                <i className="bi bi-x-lg" />
              </button>
              <div className="news-fan">
                {waiting.slice(0, 3).map((b) => (
                  <Cover key={b.id} src={b.cover} title={b.title} className="book-cover" />
                ))}
              </div>
              <div>
                <span className="news-tag">ACHTUNG</span>
                <b>Neues Bewertungssystem</b>
                <small>Bitte updaten, danke. {waiting.length === 1 ? "1 Buch wartet." : `${waiting.length} Bücher warten.`}</small>
                <a className="news-go" href="#neu-bewerten">
                  <i className="bi bi-star-fill" /> Neu bewerten
                </a>
              </div>
            </div>
          )}

          {/* Bis zum ersten Öffnen oder Schließen große Neu-Karte, danach der kleine Chip */}
          {januar && seen !== januar.year && (
            <div className="news-card">
              <button type="button" className="news-x" aria-label="Schließen" onClick={() => markSeen(januar)}>
                <i className="bi bi-x-lg" />
              </button>
              <div className="news-fan">
                {januar.books.slice(0, 3).map((b, i) => (
                  <Cover key={i} src={b.cover} title={b.title} className="book-cover" />
                ))}
              </div>
              <div>
                <span className="news-tag">NEU</span>
                <b>Dein Jahr {januar.year} in Büchern</b>
                <small>Der Jahresrückblick ist da</small>
                <button
                  type="button"
                  className="news-go"
                  onClick={() => {
                    markSeen(januar);
                    setStory(januar);
                  }}
                >
                  <i className="bi bi-play-fill" /> Ansehen
                </button>
              </div>
            </div>
          )}
          {januar && seen === januar.year && (
            <button type="button" className="chip-btn br-chip br-januar" onClick={() => setStory(januar)}>
              <i className="bi bi-stars" /> Jahresrückblick {januar.year}
            </button>
          )}

          {reading.length > 0 && (
            <div className="read-head">
              <div className="section-head static">
                <span>Lese ich gerade</span>
                {reading.length > 0 && <span className="mono muted">{reading.length}</span>}
                <span className="rule" />
              </div>
            </div>
          )}

          {reading.length > 0 && (
            <div className="read-carousel">
              {reading.map((b) => (
                <div key={b.id} className="read-slide">
                  <button type="button" className="read-cover again-wrap" aria-label={`${b.title} öffnen${b.started ? `, ${sinceText(b.started)}` : ""}`} onClick={() => setRate(b)}>
                    <Cover src={b.cover} title={b.title} eager />
                    {b.started && <CoverDays text={daysText(b.started)} />}
                    <Again n={(b.reads?.length ?? 0) + 1} />
                  </button>
                </div>
              ))}
            </div>
          )}

          {wish.length > 0 && (
            <>
              <div className="section-head static">
                <span>Merkliste</span>
                <span className="mono muted">{wish.length}</span>
                <span className="rule" />
              </div>
              <WishStrip wish={wish} open={fanned} setOpen={setFanned} onPick={setRate} />
            </>
          )}

        </>
      )}


      <Blasen
        api={api}
        released={released}
        onReleased={(b) => {
          setRate(b);
          change(b, { out: false }, true);
        }}
      />
      {year === null && !rate && !story && <KiStern api={api} />}

      {sharing && <ShareSheet api={api} book={sharing} onClose={() => setSharing(null)} onSent={() => notify("Geteilt", "p")} />}

      {story && <BuecherRueckblick api={api} y={story} onCrown={crown} onClose={() => setStory(null)} />}

      {rate && (
        <div className="book-page" aria-label={rate.title}>
            <button type="button" className="icon-btn book-back" aria-label="Zurück" onClick={() => setRate(null)}>
              <i className="bi bi-arrow-left" />
            </button>
            <Cover src={rate.cover} title={rate.title} className="book-cover rate-cover" />
            <button type="button" className={`cover-swap${covers ? " on" : ""}`} aria-expanded={!!covers} onClick={() => (covers ? setCovers(null) : findCovers(rate))}>
              <i className="bi bi-arrow-left-right" /> Cover tauschen
            </button>
            {coverPick}
            <div className="rate-title">{rate.title}</div>
            <div className="media-where mono">{rate.status === "merk" ? [rate.author, publishedText(rate.published)].filter(Boolean).join(" · ") : rate.author}</div>
            {genreOpen?.id === rate.id ? (
              <div className="genre-box">
                <div className="small muted">Welches Genre passt?</div>
                <div className="genre-row" role="group" aria-label="Genre">
                  {(genreOpen.all ? GENRES : genreChoices(rate)).map((g) => (
                    <button key={g} type="button" className={`genre-btn${rate.genre === g ? " active" : ""}`} aria-pressed={rate.genre === g} onClick={() => {
                        setGenreOpen(null);
                        if (g !== rate.genre) change(rate, { genre: g }, true);
                      }}>
                      {g}
                    </button>
                  ))}
                </div>
                {!genreOpen.all && (
                  <button type="button" className="genre-all" onClick={() => setGenreOpen({ id: rate.id, all: true })}>
                    Alle Genres
                  </button>
                )}
              </div>
            ) : (
              <button type="button" className={`genre-btn genre-now${rate.genre ? " active" : ""}`} aria-expanded={false} onClick={() => setGenreOpen({ id: rate.id, all: false })}>
                {rate.genre ?? "Genre wählen"} <i className="bi bi-pencil" />
              </button>
            )}
            {rate.status === "gelesen" && (
              <button type="button" className="rate-now" aria-expanded={edit === "rate"} onClick={() => setEdit(edit === "rate" ? null : "rate")}>
                {rate.rating == null ? (
                  <span>Neu bewerten</span>
                ) : (
                  <>
                    <Stars rating={rate.rating} big />
                    <span>{STUFEN[rate.rating].name}</span>
                  </>
                )}
              </button>
            )}
            {rate.status === "gelesen" && <FriendRatings api={api} bookId={rate.id} rating={rate.rating} />}
            {edit === "rate" && rate.status !== "gelesen" && rate.rating != null ? (
              <div className="small muted">
                Bisher <Stars rating={rate.rating} />. Stimmt das noch?
              </div>
            ) : null}
            {late && edit === "rate" && (
              <div className="rate-dates">
                <label className="field">
                  <span>Lesejahr</span>
                  <select value={late.year} onChange={(e) => setLate({ ...late, year: Number(e.target.value) })}>
                    {YEAR_OPTIONS.map((y) => (
                      <option key={y} value={y}>
                        {y || "unbekannt"}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span>Dauer in Tagen</span>
                  <input type="number" inputMode="numeric" min={1} max={3649} placeholder="optional" value={late.days} onChange={(e) => setLate({ ...late, days: e.target.value })} />
                </label>
              </div>
            )}
            {edit === "rate" && (
              <StarList
                rating={rate.rating}
                book={rate}
                onRate={(r) => {
                  setEdit(null);
                  const days = Number(late?.days);
                  const extra = late ? { year: late.year, ...(Number.isInteger(days) && days > 0 && days < 3650 ? { days } : {}) } : {};
                  change(rate, { status: "gelesen", rating: r, ...extra }, true); // Buchseite bleibt offen: dort steht, wie die Freunde es fanden
                }}
              />
            )}
            {edit !== "rate" && <Klappentext api={api} id={rate.id} title={rate.title} author={rate.author} />}
            {edit === null || edit === "dur" || edit === "pages" || edit === "year" ? (
              <div className="rate-tiles">
                {rate.status !== "merk" && (
                  <button type="button" className={`btn rate-tile${edit === "dur" ? " on" : ""}`} aria-expanded={edit === "dur"} onClick={() => setEdit(edit === "dur" ? null : "dur")}>
                    <i className="bi bi-hourglass-split" />{" "}
                    {rate.status === "lese"
                      ? rate.started
                        ? sinceText(rate.started)
                        : "Start eintragen"
                      : readHours(rate) != null
                        ? `in ${durationText(readHours(rate) as number).replace("Tage", "Tagen")}`
                        : "Dauer eintragen"}
                  </button>
                )}
                {rate.status === "gelesen" && (
                  <button type="button" className={`btn rate-tile${edit === "pages" ? " on" : ""}`} aria-expanded={edit === "pages"} onClick={() => setEdit(edit === "pages" ? null : "pages")}>
                    <i className="bi bi-file-text" /> {rate.pages ? `${rate.pages.toLocaleString("de-DE")} Seiten` : "Seiten eintragen"}
                  </button>
                )}
                {rate.status === "gelesen" && (
                  <button type="button" className={`btn rate-tile${edit === "year" ? " on" : ""}`} aria-expanded={edit === "year"} onClick={() => setEdit(edit === "year" ? null : "year")}>
                    <i className="bi bi-calendar3" /> {rate.year ? `Lesejahr ${rate.year}` : "Lesejahr unbekannt"}
                  </button>
                )}
                {rate.status === "gelesen" && (
                  <button type="button" className="btn rate-tile" onClick={() => readAgain(rate)}>
                    <i className="bi bi-arrow-repeat" /> Noch mal lesen
                  </button>
                )}
                {rate.status === "lese" && (
                  <>
                    <button type="button" className="btn rate-tile" onClick={() => setEdit("rate")}>
                      <i className="bi bi-check-lg" /> Fertig gelesen
                    </button>
                    <button type="button" className="btn rate-tile" onClick={() => change(rate, { status: "merk" })}>
                      <i className="bi bi-pause" /> Pause
                    </button>
                  </>
                )}
                {rate.status === "merk" && (
                  <button type="button" className="btn rate-tile" onClick={() => change(rate, { status: "lese" })}>
                    <i className="bi bi-book" /> Lesen
                  </button>
                )}
                {(rate.status !== "gelesen" || (rate.rating ?? 0) > 0) && edit === null && (
                  <button type="button" className="btn rate-tile share-tile" onClick={() => setSharing(rate)}>
                    <i className="bi bi-send-fill" /> Teilen
                  </button>
                )}
              </div>
            ) : null}
            {rate.status === "gelesen" && edit === null && (
              <button type="button" role="switch" aria-checked={!!rate.recIgnore} className={`rec-ignore${rate.recIgnore ? " on" : ""}`} onClick={() => change(rate, { recIgnore: !rate.recIgnore }, true)}>
                <i className="bi bi-eye-slash" />
                <span>
                  Für Empfehlungen ignorieren
                  <small>Zählt nicht zu deinem Geschmack</small>
                </span>
                <span className="rec-switch" />
              </button>
            )}
            {edit === "year" && (
              <div className="rate-dates">
                <label className="field">
                  <span>Lesejahr</span>
                  <select value={rate.year ?? 0} onChange={(e) => change(rate, { year: Number(e.target.value) }, true)}>
                    {YEAR_OPTIONS.map((y) => (
                      <option key={y} value={y}>
                        {y || "unbekannt"}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {edit === "pages" && (
              <div className="rate-dates">
                <label className="field">
                  <span>Seiten</span>
                  <input
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={9999}
                    defaultValue={rate.pages ?? ""}
                    onBlur={(e) => {
                      const n = Number(e.target.value);
                      if (Number.isInteger(n) && n > 0 && n < 10000 && n !== rate.pages) change(rate, { pages: n }, true);
                    }}
                  />
                </label>
              </div>
            )}
            {edit === "dur" && (
              <div className="rate-dates">
                <label className="field">
                  <span>Angefangen</span>
                  <input type="datetime-local" value={rate.started?.length === 10 ? `${rate.started}T00:00` : (rate.started ?? "")} onChange={(e) => e.target.value && change(rate, { started: e.target.value }, true)} />
                </label>
                {rate.status === "gelesen" && (
                  <label className="field">
                    <span>Fertig</span>
                    <input type="datetime-local" value={rate.finished ?? ""} onChange={(e) => e.target.value && change(rate, { finished: e.target.value }, true)} />
                  </label>
                )}
              </div>
            )}
            {rate.reads?.length ? (
              <div className="read-list">
                <span className="muted small">Früher gelesen</span>
                {[...rate.reads].reverse().map((r, i) => (
                  <div key={i} className="read-list-row">
                    <span>{r.year ?? "?"}</span>
                    <span>{readHours({ ...rate, ...r }) != null ? `in ${durationText(readHours({ ...rate, ...r }) as number).replace("Tage", "Tagen")}` : "–"}</span>
                  </div>
                ))}
              </div>
            ) : null}
            {rate.status !== "merk" && <Notizen key={rate.id} api={api} bookId={rate.id} />}
            <div className="rate-links">
              <button type="button" className="danger" onClick={() => remove(rate)}>
                Entfernen
              </button>
            </div>
        </div>
      )}
    </section>
  );
}
