import { useEffect, useState } from "react";

import { notify } from "./meldungen";
import type { NookApi } from "./api";
import { Avatar, gross } from "./Avatar";
import { Hearts } from "./Buecher";
import { Cover, MonatsRueckblick } from "./BuecherRueckblick";
import { monthReview } from "./buecher";
import { dropGoodreads, goodreadsBubble } from "./goodreads";
import { Goodreads } from "./Goodreads";
import { FRIENDS_CHANGED, friendsChanged, POLL_MS, REGAL_CHANGED, REGAL_OPEN } from "./poll";
import { Regal } from "./Regal";
import { decided } from "./regal";
import type { Book, BookHit, Person, RegalItem, Share } from "./types";

const MAX = 3;
const MONAT_KEY = "nook.monat-gesehen";
const TEXT = { lese: "liest gerade", bewertet: "hat bewertet", merk: "hat gemerkt", herz: "mag, dass du es geteilt hast" } as const;

type Request = Person;

/** Pink leuchtende Blasen rechts unten: geteilte Bücher und Freundschaftsanfragen. Höchstens drei, Rest als „+N“. */
export function Blasen({ api, onKeep, onMine }: { api: NookApi; onKeep: (hit: BookHit) => void; onMine: (title: string) => boolean }) {
  const [shares, setShares] = useState<Share[]>([]);
  const [requests, setRequests] = useState<Request[]>([]);
  const [open, setOpen] = useState<Share | Request | null>(null);
  const [all, setAll] = useState(false);
  const [regal, setRegal] = useState<RegalItem[]>([]);
  const [wizard, setWizard] = useState(false);
  const [books, setBooks] = useState<Book[]>([]);
  const [monatSeen, setMonatSeen] = useState(() => localStorage.getItem(MONAT_KEY));
  const [monat, setMonat] = useState(false);
  const [grOffer, setGrOffer] = useState(goodreadsBubble);
  const [gr, setGr] = useState(false);
  const closeGr = () => (dropGoodreads(), setGrOffer(false));
  useEffect(() => {
    api.books().then(setBooks, () => undefined);
  }, [api]);
  const m = monthReview(books);
  const monatNew = m && monatSeen !== m.key ? m : null;
  const seenMonat = () => {
    if (!m) return;
    localStorage.setItem(MONAT_KEY, m.key);
    setMonatSeen(m.key);
  };
  // Neue Blasen sofort: alle 15 s, beim Zurückkehren in die App und wenn eine Mitteilung ankommt (sw.js meldet sie)
  useEffect(() => {
    const load = () => {
      if (document.visibilityState !== "visible") return;
      api.shares().then(setShares, () => undefined);
      api.friends().then((f) => setRequests(f.incoming), () => undefined);
      api.regal().then(setRegal, () => undefined);
    };
    load();
    const timer = window.setInterval(load, POLL_MS);
    document.addEventListener("visibilitychange", load);
    navigator.serviceWorker?.addEventListener("message", load);
    window.addEventListener(FRIENDS_CHANGED, load);
    window.addEventListener(REGAL_CHANGED, load);
    const open = () => setWizard(true);
    window.addEventListener(REGAL_OPEN, open);
    return () => {
      window.removeEventListener(REGAL_CHANGED, load);
      window.removeEventListener(REGAL_OPEN, open);
      window.removeEventListener(FRIENDS_CHANGED, load);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
      navigator.serviceWorker?.removeEventListener("message", load);
    };
  }, [api]);

  const items: (Share | Request)[] = [...requests, ...shares];
  const shown = all ? items : items.slice(0, MAX);
  const done = (x: Share | Request) => {
    setOpen(null);
    if ("kind" in x) setShares(shares.filter((s) => s.id !== x.id));
    else setRequests(requests.filter((r) => r.id !== x.id));
  };
  const share = open && "kind" in open ? open : null;
  const request = open && !("kind" in open) ? open : null;

  return (
    <>
      {wizard && <Regal api={api} onClose={() => setWizard(false)} />}
      {gr && <Goodreads api={api} onClose={() => setGr(false)} />}
      {monat && m && <MonatsRueckblick api={api} m={m} onClose={() => setMonat(false)} />}
      {(items.length > 0 || monatNew || grOffer || (regal.length > 0 && !wizard)) && (
        <div className="bubbles">
          {grOffer && (
            <div className="bubble gr-bubble">
              <button type="button" className="gr-bubble-go" onClick={() => { closeGr(); setGr(true); }}>
                <span className="bubble-icon"><i className="bi bi-box-arrow-in-down" /></span>
                <span>
                  <b>Bücher von Goodreads holen?</b>
                  <small>In 3 Schritten rüber · tippen</small>
                </span>
              </button>
              <button type="button" className="gr-bubble-x" aria-label="Nicht mehr anzeigen" onClick={closeGr}>
                <i className="bi bi-x" />
              </button>
            </div>
          )}
          {monatNew && (
            <button type="button" className="bubble" onClick={() => { seenMonat(); setMonat(true); }}>
              <span className="bubble-icon"><i className="bi bi-calendar2-heart" /></span>
              <span>
                <b>Dein {monatNew.label}</b>
                <small>Monatsrückblick ist fertig</small>
              </span>
            </button>
          )}
          {regal.length > 0 && !wizard && (
            <button type="button" className="bubble" onClick={() => setWizard(true)}>
              <span className="bubble-icon"><i className="bi bi-collection" /></span>
              <span>
                <b>Regal-Import läuft</b>
                <small>{decided(regal)} von {regal.length} geprüft · Weitermachen</small>
              </span>
            </button>
          )}
          {shown.map((x) =>
            "kind" in x ? (
              <button key={x.id} type="button" className="bubble" onClick={() => setOpen(x)}>
                <Avatar id={x.avatar} size="s" />
                <span>
                  <b>{gross(x.name)}</b>
                  {x.kind === "bewertet" && x.rating != null ? <Hearts rating={x.rating} /> : <small>{TEXT[x.kind]}</small>}
                </span>
              </button>
            ) : (
              <button key={x.id} type="button" className="bubble" onClick={() => setOpen(x)}>
                <Avatar id={x.avatar} size="s" />
                <span>
                  <b>{gross(x.name)}</b>
                  <small>möchte befreundet sein</small>
                </span>
              </button>
            ),
          )}
          {!all && items.length > MAX && (
            <button type="button" className="bubble-more" aria-label="Alle zeigen" onClick={() => setAll(true)}>
              +{items.length - MAX}
            </button>
          )}
        </div>
      )}

      {share && (
        <div className="rate-backdrop" onClick={(e) => e.target === e.currentTarget && setOpen(null)}>
          <div className="rate-sheet bubble-sheet" role="dialog" aria-label={share.book.title}>
            <button type="button" className="rate-x" aria-label="Schließen" onClick={() => setOpen(null)}>
              <i className="bi bi-x-lg" />
            </button>
            <div className="bubble-who">
              {gross(share.name)} {TEXT[share.kind]}
            </div>
            <Cover src={share.book.cover} title={share.book.title} className="book-cover rate-cover" />
            <div className="rate-title">{share.book.title}</div>
            <div className="media-where mono">{share.book.author}</div>
            {share.kind === "bewertet" && share.rating != null && <Hearts rating={share.rating} big />}
            {!onMine(share.book.title) && (
              <button
                type="button"
                className="btn primary"
                onClick={() => {
                  onKeep({ googleId: share.bookId, title: share.book.title, author: share.book.author ?? "", cover: share.book.cover, published: share.book.published, genre: share.book.genre });
                  void api.dismissShare(share.id).catch(() => undefined);
                  done(share);
                }}
              >
                <i className="bi bi-bookmark-plus" /> Auf meine Merkliste
              </button>
            )}
            {share.kind !== "herz" && (
              <button
                type="button"
                className="btn share-btn"
                onClick={() => {
                  void api.heartShare(share.id).catch(() => undefined);
                  notify("Herz geschickt", "p");
                  done(share);
                }}
              >
                <i className="bi bi-heart-fill" /> Herz zurück
              </button>
            )}
            <div className="rate-links">
              <button
                type="button"
                onClick={() => {
                  void api.dismissShare(share.id).catch(() => undefined);
                  done(share);
                }}
              >
                Ausblenden
              </button>
            </div>
          </div>
        </div>
      )}

      {request && (
        <div className="rate-backdrop" onClick={(e) => e.target === e.currentTarget && setOpen(null)}>
          <div className="rate-sheet bubble-sheet" role="dialog" aria-label="Freundschaftsanfrage">
            <button type="button" className="rate-x" aria-label="Schließen" onClick={() => setOpen(null)}>
              <i className="bi bi-x-lg" />
            </button>
            <div className="bubble-who">Freundschaftsanfrage</div>
            <div className="rate-title">{gross(request.name)}</div>
            <div className="media-where">möchte mit dir befreundet sein</div>
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                void api.acceptRequest(request.id).then(friendsChanged, () => undefined);
                notify("Neue Lesefreundschaft", "p");
                done(request);
              }}
            >
              Annehmen
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                void api.dropRequest(request.id).then(friendsChanged, () => undefined);
                done(request);
              }}
            >
              Ablehnen
            </button>
          </div>
        </div>
      )}
    </>
  );
}
