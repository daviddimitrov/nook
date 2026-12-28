import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { cache, errorText, type NookApi } from "./api";
import { gross } from "./Avatar";
import { notify } from "./meldungen";
import type { Rec } from "./types";

/** Ab so vielen Pixeln zählt ein Wisch. */
export const SWIPE_PX = 40;

/** Wisch im Karussell: nach links = nächstes Buch, nach rechts = voriges. */
export function gestureOf(dx: number): "next" | "prev" | null {
  return dx <= -SWIPE_PX ? "next" : dx >= SWIPE_PX ? "prev" : null;
}

/** Höchstens 7 Punkte rund um das aktuelle Buch. */
export function dotRange(i: number, n: number): [number, number] {
  const from = Math.max(0, Math.min(i - 3, n - 7));
  return [from, Math.min(n, from + 7)];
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

const PRELOAD = 8;

const BADGE = { brandneu: "Brandneu", neu: "Neu" } as const;

/** Sterne der Freund:innen, Listen vor dem 28.12. haben keine. */
function Sterne({ n = 0 }: { n?: number }) {
  return <span className="rc-stars">{Array.from({ length: n }, (_, k) => <i key={k} className="bi bi-star-fill" />)}</span>;
}

/** Empfehlungen als Karussell (Entwurf C, 21.12.): Nachbar-Cover schauen rein, wischen oder antippen blättert.
 *  Klappentext klappt auf. Alles passt ohne Scrollen auf den Bildschirm. */
export const EVERY_DAYS = 30;

/** Zeit vom Server (UTC ohne Zone) als Date. */
export const utc = (at: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(at) ? at : `${at}Z`);

/** Hinweis bei leerer Liste: wann neue Empfehlungen kommen. */
export function nextText(next: Date | null, now = Date.now()): string {
  if (!next || next.getTime() <= now) return "Neue kommen in der nächsten Nacht.";
  return `Neue kommen am ${next.toLocaleDateString("de-DE", { day: "numeric", month: "long" })}.`;
}

/** Kleiner KI-Stern unten links auf dem Startbildschirm (Entwurf A2, 21.12.), nur mit mindestens einer Empfehlung. */
export function KiStern({ api }: { api: NookApi }) {
  const [n, setN] = useState(() => cache.get<Rec[]>(RECS)?.length ?? 0);
  useEffect(() => {
    api.recs().then((all) => setN(all.filter((x) => x.cover).length), () => undefined);
  }, [api]);
  if (!n) return null;
  return (
    <a className="ki-stern" href="#empfehlungen" aria-label="Empfehlungen für dich">
      <i className="bi bi-stars" />
    </a>
  );
}

export function Empfehlungen({ api }: { api: NookApi }) {
  const [recs, setRecs] = useState<Rec[] | null>(() => cache.get<Rec[]>(RECS));
  const [at, setAt] = useState(0);
  const [open, setOpen] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [height, setHeight] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const start = useRef<number | null>(null);

  // Nächste Liste: 30 Tage nach der letzten Berechnung (Davids Entscheidung 21.12.)
  const [next, setNext] = useState<Date | null>(null);
  useEffect(() => {
    api.recsRun().then((run) => setNext(run.at ? new Date(utc(run.at).getTime() + EVERY_DAYS * 86_400_000) : null), () => undefined);
  }, [api]);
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
  // Cover der nächsten Bücher schon laden, damit beim Blättern keins leer bleibt
  useEffect(() => {
    for (const x of recs?.slice(Math.max(at - 1, 0), at + PRELOAD) ?? []) if (x.cover) new Image().src = x.cover;
  }, [recs, at]);
  const loaded = recs !== null;
  // Bis zum unteren Bildschirmrand, nicht weiter: kein Scrollen
  useLayoutEffect(() => {
    const fit = () => box.current && setHeight(window.innerHeight - box.current.getBoundingClientRect().top - 12);
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [loaded]);

  if (recs === null) return <div className="empty">Lädt …</div>;
  if (!recs.length) return <div className="empty">Gerade keine Empfehlungen. {nextText(next)}</div>;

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
  const drop = (id: string) => setRecs((all) => all && all.filter((x) => x.id !== id));
  const img = (x: Rec, className: string, onClick?: () => void) => (
    <img
      key={x.id}
      className={className}
      src={x.cover ?? ""}
      alt=""
      onClick={onClick}
      onError={() => drop(x.id)}
      onLoad={(e) => e.currentTarget.naturalWidth < 60 && drop(x.id)}
    />
  );
  const cd = r.status === "bald" ? countdown(r.release, now) : null;
  const [from, to] = dotRange(i, recs.length);

  return (
    <div ref={box} className={`rc${open ? " open" : ""}`} style={height ? { height } : undefined}>
      <div
        className="rc-car"
        onPointerDown={(e) => (start.current = e.clientX)}
        onPointerUp={(e) => {
          const g = start.current === null ? null : gestureOf(e.clientX - start.current);
          start.current = null;
          if (g) go(i + (g === "next" ? 1 : -1));
        }}
      >
        {i > 0 && img(recs[i - 1], "rc-side l", () => go(i - 1))}
        {i < recs.length - 1 && img(recs[i + 1], "rc-side r", () => go(i + 1))}
        <div className="rc-main" key={r.id}>
          {img(r, "rc-cover")}
          {r.status && r.status !== "bald" && <span className="rc-badge">{BADGE[r.status]}</span>}
          {friendsOf(r).length > 0 && (
            <>
              <div className="rc-fav">
                {friendsOf(r).map((b) => (
                  <span key={b.label} className="rc-ring"><img src={`/avatare/${b.avatar}.webp`} alt="" /></span>
                ))}
              </div>
              <span className="rc-favpill">{friendsOf(r).map((b) => gross(b.label)).join(" & ")} ♥♥♥</span>
            </>
          )}
        </div>
      </div>
      <div className="rc-dots" aria-label={`${i + 1} von ${recs.length}`}>
        {recs.slice(from, to).map((x, k) => <i key={x.id} className={from + k === i ? "on" : ""} />)}
      </div>
      <div className="rc-info">
        <div className="rc-head">{r.head}</div>
        <h2 className="rc-title">{r.title}</h2>
        <div className="muted">{r.author}{r.status === "bald" ? ` · ${soonText(r.release)}` : ""}</div>
        {!open && (
          <>
            {cd && <div className="rc-cd"><b>{cd.days}</b> Tage <b>{String(cd.hours).padStart(2, "0")}</b> Std</div>}
            <div className="rc-band">
              <span>{[1, 2, 3, 4, 5].map((k) => <i key={k} className={k <= r.band ? "on" : ""} />)}</span>
              {BANDS[r.band] ?? ""}
            </div>
            <div className="rc-chips">
              {r.bars.map((b) => (
                <span key={b.label} className={b.friend ? "f" : ""}>
                  {b.friend ? gross(b.label) : b.label}
                  {b.friend && <Sterne n={b.stars} />}
                  <span className="lv">{[1, 2, 3, 4, 5].map((k) => <i key={k} className={k <= b.level ? "on" : ""} />)}</span>
                </span>
              ))}
            </div>
          </>
        )}
      </div>
      {r.blurb && (
        <button type="button" className="rc-acc" onClick={() => setOpen(!open)}>
          <div className="rc-top">
            <b>Klappentext</b>
            {/* Genre + Jahr der Erstausgabe (Entwurf C 21.12.), Jahr nicht bei „erscheint bald“ */}
            <span>
              {r.genre && <i>{r.genre}</i>}
              {r.published && r.status !== "bald" && <i>{r.published.slice(0, 4)}</i>}
            </span>
          </div>
          <p>{r.blurb}</p>
          <span>{open ? "Zuklappen ▴" : "Weiterlesen ▾"}</span>
        </button>
      )}
      <div className="rc-acts">
        <button type="button" className="no" aria-label="Nicht für mich" onClick={() => decide("nein")}><i className="bi bi-x-lg" /></button>
        <button type="button" className="yes" aria-label="Auf die Merkliste" onClick={() => decide("merk")}><i className="bi bi-bookmark-heart-fill" /></button>
      </div>
    </div>
  );
}

/** Freund:innen mit Profilbild, deren Lieblingsbuch das ist (Avatare auf dem Cover, Entwurf A 21.12.) */
const friendsOf = (r: Rec) => r.bars.filter((b) => b.friend && b.avatar);
