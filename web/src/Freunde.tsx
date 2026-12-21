import { useEffect, useRef, useState } from "react";

import { ask, notify } from "./meldungen";
import { cache, errorText, type NookApi } from "./api";
import { Avatar } from "./Avatar";
import { Hearts } from "./Buecher";
import { Cover } from "./BuecherRueckblick";
import { alsBuecher, NAH, neuesterTyp, paare, spectra } from "./dna";
import { lesetypBild } from "./lesetypen";
import type { Book, CommonBook, Friend, Friends } from "./types";
import { ShareImageButton } from "./ui";
import { FreundeGeliebt } from "./FreundeGeliebt";
import { friendsChanged } from "./poll";

const STATE_TEXT = { friend: "Ihr seid befreundet", out: "Anfrage gesendet", in: "Hat dich angefragt" } as const;

export function inviteLink(code: string): string {
  return `${window.location.origin}/?einladung=${encodeURIComponent(code)}`;
}

/** Freundesprofil (Entwurf B „Bühne“): Lesetypen als Kartenpaar, Zahlen, Karussells für gemeinsam gelesen und Tipps, darunter die Lese-DNA. */
function Profil({ api, friend, common }: { api: NookApi; friend: Friend; common: CommonBook[] | null }) {
  const [books, setBooks] = useState<{ mine: Book[]; theirs: Book[] } | null>(null);
  const [tipps, setTipps] = useState<number | null>(null);
  const [allDna, setAllDna] = useState(false);
  const [allCommon, setAllCommon] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    Promise.all([api.books(), api.friendDna(friend.id)]).then(([mine, theirs]) => setBooks({ mine, theirs: alsBuecher(theirs) }), () => undefined);
  }, [api, friend.id]);
  const typ = books && { me: neuesterTyp(books.mine), fr: neuesterTyp(books.theirs) };
  const lines = books ? paare(spectra(books.mine), spectra(books.theirs)) : [];
  const shown = allDna ? lines : lines.slice(0, 5);
  return (
    <>
      {typ?.me && typ.fr && (
        <div className="stage">
          {([["me", "Du", typ.me], ["fr", friend.name, typ.fr]] as const).map(([k, who, t]) => (
            <div key={k} className={`stage-card ${k}`}>
              <img src={lesetypBild(t.typ.nr)} alt="" />
              <b>{t.typ.name}</b>
              <small>
                {who} · {t.year}
              </small>
            </div>
          ))}
          <span className="stage-x">×</span>
        </div>
      )}
      <div className="stage-stats">
        <div>
          <b>{friend.common}</b>
          <small>gemeinsam</small>
        </div>
        <div>
          <b>{tipps ?? "–"}</b>
          <small>Tipps</small>
        </div>
        <div>
          <b>{books ? lines.filter((l) => Math.abs(l.a - l.b) < NAH).length : "–"}</b>
          <small>ganz gleich</small>
        </div>
      </div>

      {common && common.length > 0 && (
        <>
          <div className="section-head static">
            <span>Gemeinsam gelesen</span>
            <span className="rule" />
            <button type="button" className="link-btn" onClick={() => setAllCommon(!allCommon)}>
              {allCommon ? "Weniger" : `Alle ${common.length}`} <i className={`bi bi-chevron-${allCommon ? "up" : "right"}`} />
            </button>
          </div>
          {allCommon ? (
            <div className="common-list">
              <div className="common-head">
                <span>Du</span>
                <span>{friend.name}</span>
              </div>
              {common.map((b) => (
                <div key={b.id} className="row common-row">
                  <Cover src={b.cover} title={b.title} className="common-cover" />
                  <b>{b.title}</b>
                  <Hearts rating={b.mine} />
                  <Hearts rating={b.theirs} />
                </div>
              ))}
            </div>
          ) : (
            <div className="carousel">
              {common.map((b) => (
                <div key={b.id} className="car-item">
                  <Cover src={b.cover} title={b.title} className="car-cover" />
                  <span className="car-hearts me">
                    <Hearts rating={b.mine} />
                  </span>
                  <span className="car-hearts fr">
                    <Hearts rating={b.theirs} />
                  </span>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      <FreundeGeliebt api={api} friend={friend.id} name={friend.name} onCount={setTipps} />

      {lines.length > 0 && (
        <>
          <div ref={ref} className="dna">
            <div className="section-head static">
              <span>Lese-DNA</span>
              <span className="rule" />
            </div>
            {shown.map((l) => (
              <div key={l.left} className="dna-sp">
                <div className="dna-lab">
                  <span>{l.left}</span>
                  <span>{l.right}</span>
                </div>
                <div className="dna-line">
                  <i className={`dna-bridge ${l.a < l.b ? "ab" : "ba"}`} style={{ left: `${Math.min(l.a, l.b) * 100}%`, width: `${Math.abs(l.a - l.b) * 100}%` }} />
                  <i className="dna-dot me" style={{ left: `${l.a * 100}%` }} />
                  <i className="dna-dot fr" style={{ left: `${l.b * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
          {lines.length > shown.length && (
            <button type="button" className="link-btn dna-more" onClick={() => setAllDna(true)}>
              Alle {lines.length} zeigen <i className="bi bi-chevron-down" />
            </button>
          )}
          <ShareImageButton target={ref} filename={`lese-dna-${friend.name}.png`} version={`${friend.id}${shown.length}`} />
        </>
      )}
    </>
  );
}

/** Freundesliste: per exaktem Benutzernamen suchen, Anfragen annehmen, Einladungslink teilen. */
export function Freunde({ api }: { api: NookApi }) {
  const [data, setData] = useState<Friends | null>(() => cache.get<Friends>("friends"));
  const [query, setQuery] = useState("");
  const [hit, setHit] = useState<Awaited<ReturnType<NookApi["findUser"]>> | "none" | null>(null);
  const [open, setOpen] = useState<Friend | null>(null);
  const [common, setCommon] = useState<CommonBook[] | null>(null);

  const load = () =>
    api.friends().then((d) => {
      setData(d);
      cache.set("friends", d);
    }, () => undefined);
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);

  const search = () => {
    const name = query.trim().toLowerCase();
    if (name.length < 3) return;
    api.findUser(name).then(setHit, () => setHit("none"));
  };
  const act = (run: Promise<unknown>, text: string) =>
    run.then(
      () => {
        friendsChanged();
        notify(text, "p");
        setHit(null);
        setQuery("");
        void load();
      },
      (e: unknown) => notify(errorText(e, "Hat nicht geklappt."), "e"),
    );
  const invite = async () => {
    try {
      // Jeder Druck macht einen neuen Link (14 Tage gültig), die früheren bleiben gültig
      const text = `Komm zu Purl und teile, was du liest: ${inviteLink(await api.newInvite())}`;
      if (navigator.share) await navigator.share({ title: "Purl", text });
      else {
        await navigator.clipboard.writeText(text);
        notify("Link kopiert", "p");
      }
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) notify("Link konnte nicht geteilt werden", "e");
    }
  };
  const openFriend = (f: Friend) => {
    setOpen(f);
    setCommon(null);
    api.common(f.id).then(setCommon, () => setCommon([]));
  };

  if (open)
    return (
      <section className="friend-page">
        <div className="friend-top">
          <button type="button" className="chip-btn" onClick={() => setOpen(null)}>
            <i className="bi bi-chevron-left" /> Freunde
          </button>
          <button
            type="button"
            className="icon-btn"
            aria-label={`${open.name} entfernen`}
            onClick={() => {
              void ask({ title: `${open.name} entfernen?`, text: "Ihr seht dann nichts mehr voneinander. Die Person bekommt keine Nachricht.", ok: "Entfernen" }).then((yes) => {
                if (!yes) return;
                setOpen(null);
                void act(api.removeFriend(open.id), "Getrennte Wege");
              });
            }}
          >
            <i className="bi bi-three-dots" />
          </button>
        </div>
        <div className="friend-name">Du &amp; {open.name}</div>
        <Profil api={api} friend={open} common={common} />
      </section>
    );

  return (
    <section className="friends">
      <form
        className="quick"
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
      >
        <i className="bi bi-search" />
        <input type="search" aria-label="Benutzername suchen" placeholder="Benutzername" autoCapitalize="none" autoComplete="off" enterKeyHint="search" value={query} onChange={(e) => {
            setQuery(e.target.value);
            setHit(null);
          }} />
      </form>
      {hit === "none" && <div className="empty">Niemand mit genau diesem Namen</div>}
      {hit && hit !== "none" && (
        <div className="friend-hit">
          <Avatar id={hit.avatar} size="s" />
          <b>{hit.name}</b>
          {hit.state === "none" ? (
            <button type="button" className="btn primary" onClick={() => void act(api.sendRequest(hit.id), "Anfrage ist raus")}>
              Anfrage senden
            </button>
          ) : hit.state === "in" ? (
            <button type="button" className="btn primary" onClick={() => void act(api.acceptRequest(hit.id), "Neue Lesefreundschaft")}>
              Annehmen
            </button>
          ) : (
            <span className="muted small">{STATE_TEXT[hit.state]}</span>
          )}
        </div>
      )}

      {data && data.incoming.length > 0 && (
        <>
          <div className="section-head static">
            <span>Anfragen</span>
            <span className="rule" />
          </div>
          {data.incoming.map((r) => (
            <div key={r.id} className="row friend-row">
              <Avatar id={r.avatar} size="s" />
              <b>{r.name}</b>
              <button type="button" className="btn primary" onClick={() => void act(api.acceptRequest(r.id), "Neue Lesefreundschaft")}>
                Annehmen
              </button>
              <button type="button" className="icon-btn" aria-label={`${r.name} ablehnen`} onClick={() => void act(api.dropRequest(r.id), "Abgelehnt")}>
                <i className="bi bi-x-lg" />
              </button>
            </div>
          ))}
        </>
      )}

      <div className="section-head static">
        <span>Freunde</span>
        {data && <span className="mono muted">{data.friends.length}</span>}
        <span className="rule" />
      </div>
      {data?.friends.length === 0 && <div className="empty">Noch keine Freunde. Lade jemanden ein oder such nach dem Benutzernamen.</div>}
      {data?.friends.map((f) => (
        <button key={f.id} type="button" className="row friend-row" onClick={() => openFriend(f)}>
          <Avatar id={f.avatar} size="s" />
          <b>{f.name}</b>
          <span className="chip">{f.common} gemeinsam</span>
          <i className="bi bi-chevron-right muted" />
        </button>
      ))}
      {data && data.outgoing.length > 0 && (
        <div className="small muted friend-out">
          Angefragt: {data.outgoing.map((o) => o.name).join(", ")}
        </div>
      )}

      <button type="button" className="btn invite-btn" onClick={() => void invite()}>
        <i className="bi bi-link-45deg" /> Einladungslink teilen
      </button>
    </section>
  );
}
