import { useEffect, useRef, useState } from "react";

import { cache, errorText, type NookApi } from "./api";
import { Cover } from "./BuecherRueckblick";
import type { Rec } from "./types";

/** Ab so vielen Pixeln seitlich zählt ein Wisch. */
export const SWIPE_PX = 100;

export function swipeOf(dx: number): "merk" | "nein" | null {
  return dx >= SWIPE_PX ? "merk" : dx <= -SWIPE_PX ? "nein" : null;
}

const MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
export function monthOf(published?: string | null): string {
  const m = /^(\d{4})-(\d{2})/.exec(published ?? "");
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : "";
}

/** Empfehlungen als Kartenstapel (22A): rechts wischen = Merkliste, links = nie wieder. */
export function Empfehlungen({ api }: { api: NookApi }) {
  const [recs, setRecs] = useState<Rec[] | null>(() => cache.get<Rec[]>("recs"));
  const [total, setTotal] = useState(0);
  const [dx, setDx] = useState(0);
  const [message, setMessage] = useState("");
  const start = useRef<number | null>(null);

  useEffect(() => {
    api.recs().then((r) => {
      setRecs(r);
      setTotal(r.length);
      cache.set("recs", r);
    }, () => undefined);
  }, [api]);

  const decide = (kind: "merk" | "nein") => {
    if (!recs?.length) return;
    const [top, ...rest] = recs;
    setRecs(rest);
    cache.set("recs", rest);
    setDx(0);
    setMessage("");
    (kind === "merk" ? api.takeRec(top.id) : api.rejectRec(top.id)).catch((e: unknown) => {
      setRecs((r) => [top, ...(r ?? [])]);
      setMessage(errorText(e, "Hat nicht geklappt."));
    });
  };

  if (recs === null) return <div className="empty">Lädt …</div>;
  if (!recs.length)
    return <div className="empty">Gerade keine Empfehlungen. Neue kommen in der Nacht.</div>;

  const top = recs[0];
  const drag = start.current !== null;
  return (
    <div className="recs">
      <div className="rec-count mono">
        {Math.max(total - recs.length + 1, 1)} von {Math.max(total, recs.length)}
      </div>
      <div className="deck">
        {recs.slice(1, 3).reverse().map((r, i, arr) => (
          <div key={r.id} className={`deck-card ${arr.length - i === 1 ? "back" : "back2"}`}>
            <Cover src={r.cover} title={r.title} className="deck-img" />
          </div>
        ))}
        <div
          key={top.id}
          className={`deck-card top${drag ? " drag" : ""}`}
          style={{ transform: `translateX(${dx}px) rotate(${dx / 20}deg)` }}
          onPointerDown={(e) => {
            start.current = e.clientX;
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => start.current !== null && setDx(e.clientX - start.current)}
          onPointerUp={() => {
            start.current = null;
            const kind = swipeOf(dx);
            if (kind) decide(kind);
            else setDx(0);
          }}
          onPointerCancel={() => {
            start.current = null;
            setDx(0);
          }}
        >
          <Cover src={top.cover} title={top.title} className="deck-img" eager />
          <span className="stamp yes" style={{ opacity: Math.max(0, dx / SWIPE_PX) }}>Merken</span>
          <span className="stamp no" style={{ opacity: Math.max(0, -dx / SWIPE_PX) }}>Nö</span>
        </div>
      </div>
      <div className="rec-under">
        <div className="rec-title">{top.title}</div>
        <div className="muted">{top.author}</div>
        <div className="rec-chips">
          {top.genre && <span>{top.genre}</span>}
          {top.new && <span className="p">neu · {monthOf(top.published)}</span>}
          {top.reason && <span className="w">{top.reason}</span>}
        </div>
      </div>
      <div className="rec-acts">
        <button type="button" className="no" aria-label="Nicht für mich" onClick={() => decide("nein")}>
          <i className="bi bi-x-lg" />
        </button>
        <button type="button" className="yes" aria-label="Auf die Merkliste" onClick={() => decide("merk")}>
          <i className="bi bi-bookmark-plus-fill" />
        </button>
      </div>
      {message && <div className="empty">{message}</div>}
      {top.blurb && (
        <>
          <div className="rec-hint"><i className="bi bi-chevron-down" /> Klappentext</div>
          <p className="rec-blurb">{top.blurb}</p>
        </>
      )}
    </div>
  );
}
