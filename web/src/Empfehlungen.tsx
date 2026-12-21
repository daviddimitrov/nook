import { useEffect, useRef, useState } from "react";

import { cache, errorText, type NookApi } from "./api";
import { gross } from "./Avatar";
import { Cover } from "./BuecherRueckblick";
import { notify } from "./meldungen";
import type { Rec } from "./types";

/** Ab so vielen Pixeln zählt ein Wisch. */
export const SWIPE_PX = 50;

/** Wisch auf der Story: links = nächstes Buch, rechts = voriges, hoch = Klappentext, runter = zurück. */
export function gestureOf(dx: number, dy: number): "next" | "prev" | "up" | "down" | null {
  if (Math.abs(dx) < SWIPE_PX && Math.abs(dy) < SWIPE_PX) return null;
  if (Math.abs(dy) > Math.abs(dx)) return dy < 0 ? "up" : "down";
  return dx < 0 ? "next" : "prev";
}

export const BANDS = ["", "Mal was anderes", "Passt gut", "Sehr passend", "Starke Wahl", "Volltreffer"];

const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

/** Tage und Stunden bis zum Erscheinungstag (Mitternacht), nur bei genauem Tag. */
export function countdown(release: string | null | undefined, now: number): { days: number; hours: number } | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(release ?? "");
  if (!m) return null;
  const ms = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).getTime() - now;
  if (ms <= 0) return null;
  const hours = Math.floor(ms / 3_600_000);
  return { days: Math.floor(hours / 24), hours: hours % 24 };
}

/** „erscheint am 2. Januar“ oder „erscheint im Januar“ */
export function soonText(release: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(release ?? "");
  if (!m) return "erscheint bald";
  const month = MONTHS[Number(m[2]) - 1];
  return m[3] ? `erscheint am ${Number(m[3])}. ${month}` : `erscheint im ${month}`;
}

/** Neuer Name, wenn sich die Form ändert: alte gespeicherte Empfehlungen (ohne bars) brachten die Seite zum Absturz. */
const RECS = "recs.v2";

const BADGE = { brandneu: "Brandneu", neu: "Neu" } as const;

function Hearts({ n }: { n: number }) {
  return <span className="rs-hearts">{Array.from({ length: n }, (_, k) => <i key={k} className="bi bi-heart-fill" />)}</span>;
}

/** Empfehlungen als Story (Entwurf C): ein Buch je Seite. Wischen blättert, hoch = Klappentext,
 *  Knöpfe: Nicht für mich (nie wieder) und Merkliste. */
export function Empfehlungen({ api }: { api: NookApi }) {
  const [recs, setRecs] = useState<Rec[] | null>(() => cache.get<Rec[]>(RECS));
  const [at, setAt] = useState(0);
  const [open, setOpen] = useState(false);
  const [now, setNow] = useState(Date.now());
  const start = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    api.recs().then((all) => {
      const r = all.filter((x) => x.cover); // ohne Cover nie zeigen
      setRecs(r);
      cache.set(RECS, r);
    }, () => undefined);
  }, [api]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(t);
  }, []);

  if (recs === null) return <div className="empty">Lädt …</div>;
  if (!recs.length) return <div className="empty">Gerade keine Empfehlungen. Neue kommen in der Nacht.</div>;

  const i = Math.min(at, recs.length - 1);
  const r = recs[i];
  const go = (to: number) => {
    setAt(Math.max(0, Math.min(recs.length - 1, to)));
    setOpen(false);
  };
  const decide = (kind: "merk" | "nein") => {
    const rest = recs.filter((x) => x.id !== r.id);
    setRecs(rest);
    cache.set(RECS, rest);
    setOpen(false);
    (kind === "merk" ? api.takeRec(r.id) : api.rejectRec(r.id)).then(
      () => notify(kind === "merk" ? "Gemerkt" : "Weg damit", kind === "merk" ? "t" : "p"),
      (e: unknown) => {
        setRecs((now) => (now ? [...now.slice(0, i), r, ...now.slice(i)] : [r]));
        notify(errorText(e, "Hat nicht geklappt."), "e");
      },
    );
  };
  // Cover lädt nicht oder ist nur ein Platzhalter: Buch still überspringen (nicht ablehnen)
  const drop = () => setRecs(recs.filter((x) => x.id !== r.id));
  const cd = r.status === "bald" ? countdown(r.release, now) : null;
  const friends = r.bars.filter((b) => b.friend);

  return (
    <div
      className="rs"
      onPointerDown={(e) => (start.current = { x: e.clientX, y: e.clientY })}
      onPointerUp={(e) => {
        const s = start.current;
        start.current = null;
        if (!s || (e.target as HTMLElement).closest("button")) return;
        const g = gestureOf(e.clientX - s.x, e.clientY - s.y);
        if (g === "up" && r.blurb) setOpen(true);
        else if (g === "down") setOpen(false);
        else if (g) go(i + (g === "next" ? 1 : -1));
        else {
          // Tippen: linkes Drittel zurück, sonst weiter (wie im Jahresrückblick)
          const box = e.currentTarget.getBoundingClientRect();
          go(i + (e.clientX - box.left < box.width / 3 ? -1 : 1));
        }
      }}
    >
      <Cover src={r.cover} title={r.title} className="rs-bg" eager />
      <div className="rs-prog">{recs.map((x, k) => <i key={x.id} className={k < i ? "on" : k === i ? "cur" : ""} />)}</div>
      <div className="rs-top"><b>Für dich</b><span>{i + 1} / {recs.length}</span></div>
      {open ? (
        <div className="rs-read" key={`${r.id}-read`}>
          <div className="rs-mini">
            <Cover src={r.cover} title={r.title} className="rs-mini-cover" />
            <div>
              <b>{r.title}</b>
              <div className="muted">{r.author}</div>
              {r.status && r.status !== "bald" && <span className="rs-badge">{BADGE[r.status]}</span>}
            </div>
          </div>
          <p>{r.blurb.split(/(?<=[.!?…])\s+/).map((s, k) => <span key={k} style={{ animationDelay: `${k * 0.7}s` }}>{s} </span>)}</p>
          {friends.map((f) => (
            <div key={f.label} className="rs-friend">
              <span className="rs-av">{f.label.slice(0, 1).toUpperCase()}</span>
              <div><b>{gross(f.label)}</b> <Hearts n={f.hearts} /><div className="muted">hat es gelesen</div></div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rs-page" key={r.id}>
          <div className="rs-head"><span>{r.head}</span></div>
          <div className="rs-cover-wrap">
            <img
              className="rs-cover"
              src={r.cover ?? ""}
              alt=""
              onError={drop}
              onLoad={(e) => e.currentTarget.naturalWidth < 60 && drop()}
            />
            {r.status && r.status !== "bald" && <span className="rs-badge tilt">{BADGE[r.status]}</span>}
          </div>
          <h2 className="rs-title">{r.title}</h2>
          <div className="muted">{r.author}{r.status === "bald" ? ` · ${soonText(r.release)}` : r.genre ? ` · ${r.genre}` : ""}</div>
          {cd && (
            <div className="rs-cd"><div><b>{cd.days}</b><span>Tage</span></div><div><b>{String(cd.hours).padStart(2, "0")}</b><span>Std</span></div></div>
          )}
          <div className="rs-band">
            <span>{[1, 2, 3, 4, 5].map((k) => <i key={k} className={k <= r.band ? "on" : ""} />)}</span>
            {BANDS[r.band] ?? ""}
          </div>
          {r.bars.length > 0 && (
            <div className="rs-eq">
              {r.bars.map((b) => (
                <div key={b.label} className={b.friend ? "f" : ""}>
                  <span>{[1, 2, 3, 4, 5].map((k) => <i key={k} className={k <= b.level ? "on" : ""} />)}</span>
                  <small>{b.friend ? gross(b.label) : b.label}{b.friend && <> <Hearts n={b.hearts} /></>}</small>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {r.blurb && (
        <button type="button" className="rs-up" onClick={() => setOpen(!open)}>
          <i className={`bi bi-chevron-double-${open ? "down" : "up"}`} />
          {open ? "Zurück" : "Klappentext"}
        </button>
      )}
      <div className="rs-acts">
        <button type="button" className="no" aria-label="Nicht für mich" onClick={() => decide("nein")}><i className="bi bi-x-lg" /></button>
        <button type="button" className="yes" aria-label="Auf die Merkliste" onClick={() => decide("merk")}><i className="bi bi-bookmark-heart-fill" /></button>
      </div>
    </div>
  );
}
