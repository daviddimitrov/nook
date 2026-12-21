import { Fragment, useEffect, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";

import { Avatar, gross } from "./Avatar";
import type { NookApi } from "./api";
import { reducedMotion } from "./motion";
import { ShareImageButton } from "./ui";
import { monthReview, authorOfYear, bestMonth, bothRead, crownChoices, friendsRound, MANY_FRIENDS, extremes, firstYear, heightExample, heightText, pageStats, stackCm, stackOf, shareFan, timeTravel, timeline, topGenre, yearKing, type BookYear } from "./buecher";
import { lesetyp, lesetypBild, lesetypSpruch, type Lesetyp } from "./lesetypen";
import type { Book, Partner } from "./types";

const FAN_MAX = 6;

/** Zählt alle ms Millisekunden um eins hoch bis end (bei „Bewegung reduzieren“ sofort end). */
function useCount(end: number, ms: number) {
  const [n, setN] = useState(() => (reducedMotion() ? end : 0));
  useEffect(() => {
    if (n >= end) return;
    // kurze Pause vor dem ersten Schritt, damit man das Hochzählen sieht, sobald die Seite da ist
    const t = setTimeout(() => setN(n + 1), n === 0 ? ms + 400 : ms);
    return () => clearTimeout(t);
  }, [n, end, ms]);
  return Math.min(n, end);
}

/** Dauer des Hochzählens in ms: kleine Zahlen gemächlich (10 ≈ 1 s), große kaum länger (4.000 ≈ 2,2 s). */
export function countMs(end: number): number {
  return Math.round(Math.min(2200, 450 + 550 * Math.log10(Math.max(1, end))));
}

/** Standzeit einer Story-Seite: mindestens 9 s und immer 4 s länger als ihre längste Animation (Endzeiten in ms). */
export function slideMs(ends: number[]): number {
  return Math.max(9000, Math.max(0, ...ends.filter(Number.isFinite)) + 4000);
}

/** Endzeiten aller Animationen einer Seite: CSS-Animationen plus Zähler (data-end). */
function animationEnds(el: HTMLElement): number[] {
  const css = (el.getAnimations?.({ subtree: true }) ?? []).map((a) => Number(a.effect?.getComputedTiming().endTime));
  const counts = [...el.querySelectorAll<HTMLElement>("[data-end]")].map((e) => Number(e.dataset.end));
  return [...css, ...counts];
}

/** Zählt von 0 bis to, schnell anfangend und weich auslaufend, damit große Zahlen nicht ewig dauern. */
function Count({ to, format = String }: { to: number; format?: (n: number) => string }) {
  const [v, setV] = useState(() => (reducedMotion() ? to : 0));
  useEffect(() => {
    if (reducedMotion()) return;
    const t0 = performance.now() + 400; // kurze Pause, damit man den Start sieht
    let raf = 0;
    const tick = (now: number) => {
      const p = Math.min(1, Math.max(0, (now - t0) / countMs(to)));
      setV(Math.round(to * (1 - (1 - p) ** 3)));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [to]);
  return <span data-end={reducedMotion() ? 0 : 400 + countMs(to)}>{format(v)}</span>;
}

/** Cover oder, wenn keins gefunden wurde, eine Fläche im Bereichsverlauf mit dem Titel. */
export function Cover({ src, title, className = "book-cover", eager = false }: { src?: string | null; title?: string; className?: string; eager?: boolean }) {
  // Lädt das Bild nicht (kaputte Adresse, offline), kommt dieselbe Fläche wie ohne Cover
  const [failed, setFailed] = useState<string | null>(null);
  return src && failed !== src ? (
    <img className={className} src={src} alt="" loading={eager ? "eager" : "lazy"} onError={() => setFailed(src)} />
  ) : (
    <EmptyCover className={className} title={title} />
  );
}

/** Türkise Fläche mit Titel: Schrift so groß wie möglich, ohne den Rand zu berühren. */
function EmptyCover({ className, title }: { className: string; title?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const text = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const b = box.current;
    const t = text.current;
    if (!b || !t) return;
    const fit = () => {
      const w = b.clientWidth;
      const h = b.clientHeight;
      if (!w || !h) return;
      const pad = Math.round(Math.min(w, h) * 0.14);
      t.style.maxWidth = `${w - 2 * pad}px`;
      let lo = 6;
      let hi = Math.min(w / 3, 60);
      while (hi - lo > 0.5) {
        const mid = (lo + hi) / 2;
        t.style.fontSize = `${mid}px`;
        if (t.scrollHeight <= h - 2 * pad && t.scrollWidth <= w - 2 * pad + 1) lo = mid;
        else hi = mid;
      }
      t.style.fontSize = `${lo}px`;
    };
    fit();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(fit);
    ro.observe(b);
    return () => ro.disconnect();
  }, [title]);
  return (
    <div ref={box} className={`${className} empty`}>
      <span ref={text}>{title}</span>
    </div>
  );
}

/** Was im Rückblick vorkommt: Bücher oder Filme und Staffeln. */
export type Entry = { id: string; title?: string; cover?: string | null; rating?: number | null };

/** Große Slide-Texte bleiben einzeilig: zu breite werden so weit kleiner, dass sie in die Karte passen. */
function fitText(root: HTMLElement) {
  root.querySelectorAll<HTMLElement>(".br-s-num, .br-s-value, .br-year, .br-share-year").forEach((el) => {
    el.style.fontSize = "";
    if (el.scrollWidth > el.clientWidth) el.style.fontSize = `${Math.floor((parseFloat(getComputedStyle(el).fontSize) * el.clientWidth) / el.scrollWidth)}px`;
  });
}

/** Kleine Cover als Fächer. */
function Fan({ books }: { books: Entry[] }) {
  return (
    <div className="br-s-hl">
      {books.slice(0, FAN_MAX).map((b) => (
        <span key={b.id} className="br-fan-item">
          <Cover src={b.cover} title={b.title} />
        </span>
      ))}
    </div>
  );
}

/** beat: volle Herzen schlagen nacheinander von links kurz. */
function Icon({ rating, beat = false }: { rating: number; beat?: boolean }) {
  if (rating === 0)
    return beat ? (
      // ganzes Herz liegt über dem gebrochenen und verschwindet: das Herz bricht
      <span className="br-s-icon broken break">
        <i className="bi bi-heartbreak-fill" />
        <i className="bi bi-heart-fill" />
      </span>
    ) : (
      <i className="bi bi-heartbreak-fill br-s-icon broken" />
    );
  return (
    <span className={`br-s-icon${beat ? " beat" : ""}`}>
      {[1, 2, 3].map((n) => (
        <i key={n} className={`bi ${n <= rating ? "bi-heart-fill" : "bi-heart"}`} />
      ))}
    </span>
  );
}

export type Step = { rating: number; one: string; many: string };

const STEPS: Step[] = [
  { rating: 0, one: "Buch abgebrochen", many: "Bücher abgebrochen" },
  { rating: 1, one: "Buch mit einem Herz", many: "Bücher mit einem Herz" },
  { rating: 2, one: "Buch mit zwei Herzen", many: "Bücher mit zwei Herzen" },
  { rating: 3, one: "Highlight mit drei Herzen", many: "Highlights mit drei Herzen" },
];

/** Jahresrückblick als Story über der Seite: je Seite 9 s oder Antippen (linkes Drittel zurück), nach der letzten schließt sie.
 * Leere Herz-Seiten fallen weg. lead: Seiten direkt nach dem Intro. hold: so viele letzte Seiten laufen nicht ab (dort wird gewählt und geteilt). */
export function Rueckblick({ label, intro, lead = [], entries, steps, extra = [], hold = 0, onClose }: { label: string; intro: ReactNode; lead?: ReactNode[]; entries: Entry[]; steps: Step[]; extra?: ReactNode[]; hold?: number; onClose: () => void }) {
  const [slide, setSlide] = useState(0);
  const page = useRef<HTMLDivElement>(null);
  const [ms, setMs] = useState(9000);
  useLayoutEffect(() => {
    if (!page.current) return;
    fitText(page.current);
    setMs(slideMs(animationEnds(page.current)));
  }, [slide]);
  const slides = [
    intro,
    ...lead,
    ...steps.flatMap((s) => {
      const books = entries.filter((b) => b.rating === s.rating);
      if (!books.length) return [];
      return [
        <>
          <Icon rating={s.rating} beat />
          <div className="br-s-num">{books.length}</div>
          <div className="br-s-label">{books.length === 1 ? s.one : s.many}</div>
          <Fan books={books} />
        </>,
      ];
    }),
    ...extra,
  ];
  // Nach der letzten Seite bleibt die Story stehen: geschlossen wird nur über das X
  const next = () => setSlide(Math.min(slide + 1, slides.length - 1));
  const [paused, setPaused] = useState(false);
  // Am Mac: Pfeiltasten blättern, Leertaste hält an, Esc schließt
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") setSlide((x) => Math.min(x + 1, slides.length - 1));
      else if (e.key === "ArrowLeft") setSlide((x) => Math.max(0, x - 1));
      else if (e.key === " ") {
        e.preventDefault();
        setPaused((x) => !x);
      } else if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [slides.length, onClose]);
  const tap = (e: MouseEvent<HTMLButtonElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    if (e.clientX - r.left < r.width / 3) setSlide(Math.max(0, slide - 1));
    else next();
  };
  return (
    <div className="rate-backdrop">
      <div className={`br-wrap${paused ? " paused" : ""}`}>
      <button type="button" className="br-arrow prev" aria-label="Zurück" onClick={() => setSlide(Math.max(0, slide - 1))}>
        <i className="bi bi-chevron-left" />
      </button>
      <button type="button" className="br-arrow next" aria-label="Weiter" onClick={next}>
        <i className="bi bi-chevron-right" />
      </button>
      <button type="button" className="rate-x br-x" aria-label="Schließen" onClick={onClose}>
        <i className="bi bi-x-lg" />
      </button>
      <button type="button" className="br-story" aria-label={`${label}, weiter`} onClick={tap}>
        <div className="br-bars">
          {slides.map((_, i) => (
            <span key={i} className={i < slide || (i === slide && i >= slides.length - hold) ? "on" : ""}>
              {i === slide && i < slides.length - hold && <span key={slide} className="br-bar-run" style={{ animationDuration: `${ms}ms` }} onAnimationEnd={next} />}
            </span>
          ))}
        </div>
        {/* key: jede Seite neu einhängen, damit Zähler und Animationen von vorn laufen */}
        <div key={slide} ref={page} className="br-page">
          {slides[slide]}
        </div>
      </button>
      <div className="br-keys"><kbd>←</kbd> <kbd>→</kbd> blättern · <kbd>Leertaste</kbd> {paused ? "weiter" : "Pause"} · <kbd>Esc</kbd> schließen</div>
      </div>
    </div>
  );
}

/** Seite mit großem Cover (bei Gleichstand mehreren) und der Dauer. */
function Duration({ title, books, text }: { title: string; books: Entry[]; text: string }) {
  return (
    <>
      <div className="br-s-eyebrow">{title}</div>
      <div className="br-s-hl br-s-big">
        {books.slice(0, FAN_MAX).map((b) => (
          <Cover key={b.id} src={b.cover} title={b.title} />
        ))}
      </div>
      <div className="br-s-num br-s-dur">
        <Count to={parseInt(text, 10)} format={(n) => text.replace(/\d+/, String(n))} />
      </div>
    </>
  );
}

/** Jedes Buch ein leuchtender Balken vom Start bis zum Ende, übers Jahr gelegt. */
function Timeline({ t }: { t: NonNullable<ReturnType<typeof timeline>> }) {
  return (
    <>
      <div className="br-s-eyebrow">So lief dein Jahr</div>
      <div className="br-tl">
        {"JFMAMJJASOND".split("").map((m, i) => (
          <span key={i} className="br-tl-month" style={{ left: `${(i / 12) * 100}%` }}>
            {m}
          </span>
        ))}
        {t.bars.map((b, i) => (
          <div key={b.book.id} className="br-tl-row">
            {/* Balken ziehen sich nacheinander von links, der Titel erscheint danach */}
            <span className="br-tl-bar" style={{ left: `${b.from * 100}%`, width: `max(${(b.to - b.from) * 100}%, 6px)`, animationDelay: `${0.3 + i * 0.25}s` }} />
            <span
              className={`br-tl-title${b.from > 0.55 ? " left" : ""}`}
              style={{ ...(b.from > 0.55 ? { right: `${(1 - b.from) * 100}%` } : { left: `${b.to * 100}%` }), animationDelay: `${0.6 + i * 0.25}s` }}
            >
              {b.book.title}
            </span>
          </div>
        ))}
      </div>
      {t.pauseWeeks >= 2 && <div className="br-s-label">Längste Pause: {t.pauseWeeks} Wochen</div>}
    </>
  );
}

/** Eine Rückblick-Seite mit Überschrift, großem Wert, Zusatz und Cover-Fächer. */
function Feature({ eyebrow, value, label, books }: { eyebrow: string; value: string; label: string; books: Entry[] }) {
  return (
    <>
      <div className="br-s-eyebrow">{eyebrow}</div>
      <div className="br-s-value">{value}</div>
      <div className="br-s-label">{label}</div>
      <Fan books={books} />
    </>
  );
}

/** Buch des Jahres antippen: Krone drauf, eine je Jahr. */
function Crown({ books, crowned, onCrown }: { books: Book[]; crowned: string | null; onCrown: (b: Book) => void }) {
  return (
    <>
      <div className="br-s-eyebrow">Dein Buch des Jahres</div>
      <div className="br-s-label">Tipp eins an</div>
      <div className="br-crown-pick">
        {books.map((b) => (
          <span
            key={b.id}
            role="button"
            tabIndex={0}
            aria-label={`${b.title} zum Buch des Jahres machen`}
            className={b.id === crowned ? "on" : ""}
            onClick={(e) => {
              e.stopPropagation();
              onCrown(b);
            }}
          >
            {b.id === crowned && <i className="bi bi-award-fill br-crown" />}
            <Cover src={b.cover} title={b.title} />
          </span>
        ))}
      </div>
    </>
  );
}

const fmt = (n: number) => n.toLocaleString("de-DE");

/** Seiten gesamt, Stapelhöhe (Vergleich von Claude Haiku, sonst nur die Höhe), dickstes und dünnstes Buch. */
function pageSlides(p: NonNullable<ReturnType<typeof pageStats>>, cm: number, compare: string | null) {
  const big = p.thickest[0].pages as number;
  return [
    <Fragment key="pg">
      <div className="br-s-eyebrow">Seiten gelesen</div>
      <div className="br-s-num br-s-pg">
        <Count to={p.total} format={fmt} />
      </div>
      <div className="br-s-label">in {p.books.length} Büchern</div>
      <Fan books={p.books} />
    </Fragment>,
    <Fragment key="hoch">
      <div className="br-s-eyebrow">Übereinander gestapelt</div>
      <div className="br-s-num br-s-pg">
        <Count to={cm} format={heightText} />
      </div>
      {compare && (
        // erscheint erst, wenn die Höhe fertig hochgezählt ist (400 ms Pause + Zähldauer)
        <div className="br-s-label br-after" style={{ animationDelay: `${400 + countMs(cm)}ms` }}>
          so hoch wie {compare}
        </div>
      )}
    </Fragment>,
    <Fragment key="tt">
      <div className="br-s-eyebrow">Dick &amp; dünn</div>
      <div className="br-tt">
        {(
          [
            ["Dickstes", p.thickest[0]],
            ["Dünnstes", p.thinnest[0]],
          ] as const
        ).map(([label, b]) => {
          // Höhe der Cover im Verhältnis der Seitenzahlen
          const h = Math.max(110, Math.round((190 * (b.pages as number)) / big));
          return (
            <div key={label} className="br-tt-col">
              <div className="br-tt-cover" style={{ height: `${h}px` }}>
                <Cover src={b.cover} title={b.title} />
              </div>
              <b>
                <Count to={b.pages as number} format={fmt} />
              </b>
              <span>{label}</span>
            </div>
          );
        })}
      </div>
    </Fragment>,
  ];
}

/** Alle Stapel nebeneinander (du und deine Freunde), Höhe im Verhältnis. Der höchste leuchtet und die Zahlen erscheinen erst, wenn alle fertig gewachsen sind. */
function Stacks({ stacks }: { stacks: [string, number][] }) {
  const max = Math.max(...stacks.map(([, cm]) => cm));
  const [grown, setGrown] = useState(reducedMotion);
  return (
    <>
      <div className="br-s-eyebrow">Übereinander gestapelt</div>
      <div className={`br-stacks${stacks.length > 3 ? " many" : ""}`}>
        {[...stacks]
          .sort((a, b) => b[1] - a[1])
          .map(([who, cm]) => {
            const h = Math.max(4, Math.round((240 * cm) / max));
            return (
              <div key={who} className={`br-stack${grown ? " fin" : ""}${grown && cm === max ? " win" : ""}${who === "Du" ? " me" : ""}`}>
                <b>{heightText(cm)}</b>
                {/* Dauer proportional zur Höhe (100 px/s): alle wachsen gleich schnell */}
                <span className="br-stack-bar" style={{ height: `${h}px`, animationDuration: `${h / 100}s` }} onAnimationEnd={() => cm === max && setGrown(true)} />
                <span>{who}</span>
              </div>
            );
          })}
      </div>
    </>
  );
}

/** Ihr zwei: wer wie viel gelesen hat, was ihr beide gelesen habt, wo ihr euch am wenigsten einig seid. */
function Together({ mine, p }: { mine: Book[]; p: Partner }) {
  const count = (books: { rating?: number | null }[]) => books.filter((b) => (b.rating ?? 0) > 0).length;
  const me = count(mine);
  const them = count(p.books);
  const { both, apart } = bothRead(mine, p.books);
  // gleich schnell zählen: die kleinere Zahl ist eher fertig; Pokal und Leuchten erst, wenn beide fertig sind
  const shown = [useCount(me, 70), useCount(them, 70)];
  const done = shown[0] === me && shown[1] === them;
  return (
    <>
      <div className="br-s-eyebrow">Du &amp; {gross(p.name)}</div>
      <div className="br-duel" data-end={reducedMotion() ? 0 : 400 + 70 * Math.max(me, them)}>
        {[
          ["Du", me, me > them, shown[0]],
          [gross(p.name), them, them > me, shown[1]],
        ].map(([name, n, win, now]) => (
          <div key={String(name)} className={`br-duel-card${done && win ? " win" : ""}`}>
            <span>
              {name} {done && win && <i className="bi bi-trophy-fill" />}
            </span>
            <b>{now}</b>
            <span>{n === 1 ? "Buch" : "Bücher"}</span>
          </div>
        ))}
      </div>
      {both.length > 0 && (
        <>
          <div className="br-s-eyebrow">Beide gelesen</div>
          <div className="br-both">
            {both.slice(0, 3).map((b) => (
              <div key={b.title}>
                <Cover src={b.cover} title={b.title} />
                <div>Du <Icon rating={b.mine} /></div>
                <div>{gross(p.name).slice(0, 1)} <Icon rating={b.theirs} /></div>
              </div>
            ))}
          </div>
        </>
      )}
      {apart && (
        <div className="br-apart">
          Am meisten uneinig: <b>{apart.title}</b>
        </div>
      )}
    </>
  );
}

type Round = ReturnType<typeof friendsRound>;
const RANK_ROWS = 8;

/** Viele Freunde 1: Rangliste nach gelesenen Büchern, du hervorgehoben (auch wenn du nicht unter den ersten bist). */
function Ranking({ r, year, me }: { r: Round; year: number; me: string | null }) {
  const top = r.ranking.slice(0, RANK_ROWS);
  const mine = r.ranking.findIndex((x) => x.me);
  const rows = mine < RANK_ROWS ? top.map((x, i) => [x, i] as const) : [...top.slice(0, -1).map((x, i) => [x, i] as const), [r.ranking[mine], mine] as const];
  const max = Math.max(1, r.ranking[0].n);
  return (
    <>
      <div className="br-s-eyebrow">{year ? `Dein Freundeskreis ${year}` : "Dein Freundeskreis"}</div>
      <div className="br-rank">
        {rows.map(([x, i]) => (
          <div key={x.name} className={`br-rank-row${x.me ? " me" : ""}`}>
            <em>{i + 1}</em>
            <Avatar id={x.me ? me : x.avatar} size="xs" />
            <b>{x.name}</b>
            <span className="br-rank-bar"><i style={{ width: `${(100 * x.n) / max}%` }} /></span>
            <strong>{x.n}</strong>
          </div>
        ))}
        {r.ranking.length > RANK_ROWS && <div className="br-rank-more">+ {r.ranking.length - RANK_ROWS} weitere</div>}
      </div>
    </>
  );
}

/** Viele Freunde 2: deine Bücher, die auch Freunde gelesen haben, mit deren Profilbildern. */
function ReadWithFriends({ r }: { r: Round }) {
  return (
    <>
      <div className="br-s-eyebrow">Mit Freunden gelesen</div>
      <div className="br-s-num">
        <Count to={r.together.length} />
      </div>
      <div className="br-s-label">{r.together.length === 1 ? "Buch hattet ihr gemeinsam" : "Bücher hattet ihr gemeinsam"}</div>
      <div className="br-with">
        {r.together.slice(0, 6).map((b) => (
          <div key={b.title}>
            <Cover src={b.cover} title={b.title} />
            <span className="br-with-who">
              {b.friends.slice(0, 4).map((f) => (
                <Avatar key={f.name} id={f.avatar} size="xs" />
              ))}
            </span>
          </div>
        ))}
      </div>
    </>
  );
}

/** Viele Freunde 3: Podest mit den meisten gemeinsamen Büchern (Platz 1 in der Mitte), darunter der größte Streit. */
function Podium({ r }: { r: Round }) {
  const order = [r.podium[1], r.podium[0], r.podium[2]].filter(Boolean);
  return (
    <>
      <div className="br-s-eyebrow">Am meisten gemeinsam</div>
      <div className="br-podium">
        {order.map((p) => (
          <div key={p.name} className={p === r.podium[0] ? "first" : ""}>
            <Avatar id={p.avatar} size="l" />
            <b>{p.name}</b>
            <span>{p.n}</span>
            <small>{p.n === 1 ? "Buch" : "Bücher"}</small>
          </div>
        ))}
      </div>
      {r.apart && (
        <div className="br-apart">
          Am meisten uneinig mit <b>{r.apart.name}</b>: <b>{r.apart.title}</b>
        </div>
      )}
    </>
  );
}

/** Lesetyp: Bild, Name und kurzer Spruch als Teilen-Bild, ohne Zahlen. */
function TypSlide({ typ, year }: { typ: Lesetyp; year: number }) {
  const life = year === 0;
  const ref = useRef<HTMLDivElement>(null);
  const [loaded, setLoaded] = useState(false);
  return (
    <>
      <div ref={ref} className="br-share">
        <div className="br-s-eyebrow">{life ? "Mein Lesetyp im Lebenswerk" : `Mein Lesetyp ${year}`}</div>
        <img className="br-typ" src={lesetypBild(typ.nr)} alt="" onLoad={() => setLoaded(true)} />
        <div className="br-s-value">{typ.name}</div>
        <div className="br-typ-spruch">{lesetypSpruch(typ.nr, life)}</div>
        <div className="br-share-brand">PURL</div>
      </div>
      <span onClick={(e) => e.stopPropagation()}>
        <ShareImageButton target={ref} filename={life ? "lesetyp-lebenswerk.png" : `lesetyp-${year}.png`} version={String(loaded)} />
      </span>
    </>
  );
}

/** Letzte Seite: Fächer der Lieblinge und die Zahlen als Bild zum Teilen. Cover als data-URL, sonst bleibt das Bild leer. */
function Share({ api, y, crowned }: { api: NookApi; y: BookYear; crowned: string | null }) {
  const life = y.year === 0;
  // Buch des Jahres (sonst das beste) in die Mitte, die nächsten abwechselnd links und rechts daneben; im Lebenswerk keins
  const king = life ? undefined : (y.books.find((b) => b.id === crowned) ?? yearKing(y.books));
  const best = king ? [king, ...shareFan(y.books.filter((b) => b !== king)).slice(0, 4)] : shareFan(y.books);
  const fan = [3, 1, 0, 2, 4].map((i) => best[i]).filter(Boolean);
  const pages = pageStats(y.books);
  const [data, setData] = useState<Record<string, string>>({});
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void Promise.all(fan.filter((b) => b.cover).map((b) => api.bookCover(b.cover as string).then((d) => [b.id, d] as const, () => [b.id, ""] as const))).then((pairs) =>
      setData(Object.fromEntries(pairs.filter(([, d]) => d))),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, y.year, crowned]);
  return (
    <>
      <div ref={ref} className="br-share">
        <div className="br-s-eyebrow">{life ? "Meine Bücher" : "Mein Lesejahr"}</div>
        <div className={`br-share-year${life ? " life" : ""}`}>{life ? "Lebenswerk" : y.year}</div>
        <div className="br-share-fan">
          {fan.map((b, i) => (
            <span key={b.id} className={`br-share-book${b === king ? " king" : ""}`} style={{ transform: `rotate(${(i - (fan.length - 1) / 2) * 9}deg)`, zIndex: Math.round(10 - 2 * Math.abs(i - (fan.length - 1) / 2)) }}>
              {b === king && <i className="bi bi-award-fill br-crown" />}
              {data[b.id] || b.cover ? <img src={data[b.id] || b.cover || ""} alt="" /> : <Cover title={b.title} />}
            </span>
          ))}
        </div>
        {king && (
          <div className="br-share-king">
            Buch des Jahres: <b>{king.title}</b>
          </div>
        )}
        <div className="br-share-stats">
          <div><b>{y.read}</b>gelesen</div>
          <div><b>{y.highlights.length}</b>Lieblinge</div>
          {pages && <div><b>{fmt(pages.total)}</b>Seiten</div>}
        </div>
        <div className="br-share-brand">PURL</div>
      </div>
      <span onClick={(e) => e.stopPropagation()}>
        <ShareImageButton target={ref} filename={life ? "lebenswerk.png" : `lesejahr-${y.year}.png`} version={Object.keys(data).join()} />
      </span>
    </>
  );
}

export function BuecherRueckblick({ api, y, onCrown, onClose }: { api: NookApi; y: BookYear; onCrown: (b: Book) => void; onClose: () => void }) {
  // Lebenswerk (year 0): abgespeckt, nur Mengen, Lesetyp, Bewertungen, Freunde und Teilen
  const life = y.year === 0;
  const x = extremes(y.books);
  const pages = pageStats(y.books);
  const cm = pages ? stackCm(pages.total, pages.books.length) : 0;
  const compare = cm ? heightExample(cm) : null;
  const t = life ? null : timeline(y.books, y.year);
  const month = bestMonth(y.books);
  const genre = topGenre(y.books);
  const author = authorOfYear(y.books);
  const time = timeTravel(y.books);
  const typ = lesetyp(y.books, life);
  const choices = life ? [] : crownChoices(y.books);
  const [crowned, setCrowned] = useState<string | null>(y.books.find((b) => b.crown)?.id ?? null);
  const [partners, setPartners] = useState<Partner[]>([]);
  const [me, setMe] = useState<string | null>(null);
  useEffect(() => {
    api.booksTogether(life ? "alle" : y.year).then(setPartners, () => undefined);
    api.me().then((m) => setMe(m.avatar), () => undefined);
  }, [api, y.year, life]);
  // Freunde ohne gelesenes Buch im Zeitraum: keine eigene Seite, aber in der Rangliste
  const active = partners.filter((p) => p.books.some((b) => (b.rating ?? 0) > 0));
  const round = active.length >= MANY_FRIENDS ? friendsRound(y.books, partners) : null;
  const stacks = partners.filter((p) => stackOf(p.books) > 0).sort((a, b) => stackOf(b.books) - stackOf(a.books));
  return (
    <Rueckblick
      label={life ? "Lebenswerk" : `Jahresrückblick ${y.year}`}
      intro={
        <>
          <div className="br-s-eyebrow">{life ? "Dein Lebenswerk" : `Dein Lesejahr ${y.year}`}</div>
          <div className="br-s-num">
            <Count to={y.read} />
          </div>
          <div className="br-s-label">{life ? "Bücher gesamt" : y.read === 1 ? "Buch gelesen" : "Bücher gelesen"}</div>
        </>
      }
      // Spannungsbogen: Mengen, wie das Jahr lief, Geschmack, dann die Bewertungen bis zu den Highlights, ihr zwei, Buch des Jahres
      lead={life ? [...(pages ? pageSlides(pages, cm, compare).slice(0, 2) : []), ...(typ ? [<TypSlide key="typ" typ={typ} year={0} />] : [])] : [
        ...(pages ? pageSlides(pages, cm, compare) : []),
        ...(t ? [<Timeline key="t" t={t} />] : []),
        ...(month ? [<Feature key="m" eyebrow="Stärkster Lesemonat" value={month.month} label={`${month.books.length} Bücher fertig gelesen`} books={month.books} />] : []),
        ...(x ? [<Duration key="l" title="Längste Lektüre" books={x.longest} text={x.long} />, <Duration key="s" title="Kürzeste Lektüre" books={x.shortest} text={x.short} />] : []),
        ...(genre ? [<Feature key="g" eyebrow="Lieblingsgenre" value={genre.genre} label={`${genre.books.length} Bücher`} books={genre.books} />] : []),
        ...(author ? [<Feature key="a" eyebrow="Autor:in des Jahres" value={author.author} label={`${author.books.length} Bücher`} books={author.books} />] : []),
        ...(time
          ? [<Feature key="z" eyebrow="Zeitreise" value={`${firstYear(time.oldest)} – ${firstYear(time.newest)}`} label={`Im Schnitt erschienen ${time.avg}`} books={[time.oldest, time.newest]} />]
          : []),
        ...(typ
          ? [
              <TypSlide key="typ" typ={typ} year={y.year} />,
            ]
          : []),
      ]}
      entries={y.books}
      steps={STEPS}
      extra={[
        ...(round
          ? [
              <Ranking key="rank" r={round} year={y.year} me={me} />,
              ...(round.together.length ? [<ReadWithFriends key="with" r={round} />] : []),
              ...(round.podium.length ? [<Podium key="podium" r={round} />] : []),
            ]
          : active.map((p) => <Together key={`p-${p.name}`} mine={y.books} p={p} />)),
        // Stapel: du und die 5 höchsten, mehr passen nicht nebeneinander
        ...(pages && stacks.length ? [<Stacks key="stacks" stacks={[["Du", cm], ...stacks.slice(0, 5).map((p): [string, number] => [p.name, stackOf(p.books)])]} />] : []),
        ...(choices.length > 1
          ? [
              <Crown
                key="c"
                books={choices}
                crowned={crowned}
                onCrown={(b) => {
                  setCrowned(b.id);
                  onCrown(b);
                }}
              />,
            ]
          : []),
        <Share key="share" api={api} y={y} crowned={crowned} />,
      ]}
      hold={choices.length > 1 ? 2 : 1}
      onClose={onClose}
    />
  );
}

type Month = NonNullable<ReturnType<typeof monthReview>>;

function MonthSlide({ m, books, label }: { m: Month; books: Book[]; label: string }) {
  return (
    <>
      <div className="br-s-eyebrow">{m.label} {m.key.slice(0, 4)}</div>
      <div className="br-s-num">
        <Count to={books.length} />
      </div>
      <div className="br-s-label">{label}</div>
      <Fan books={books} />
    </>
  );
}

/** Monatsrückblick wie der Jahresrückblick: beendete, begonnene, Teilen-Bild. Leere Seiten fehlen, es gibt keine Nullen. */
export function MonatsRueckblick({ api, m, onClose }: { api: NookApi; m: Month; onClose: () => void }) {
  const fan = (m.finished.length ? shareFan(m.finished) : m.started).slice(0, 3);
  const [data, setData] = useState<Record<string, string>>({});
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void Promise.all(fan.filter((b) => b.cover).map((b) => api.bookCover(b.cover as string).then((d) => [b.id, d] as const, () => [b.id, ""] as const))).then((pairs) =>
      setData(Object.fromEntries(pairs.filter(([, d]) => d))),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, m.key]);
  const pages = [
    ...(m.finished.length ? [<MonthSlide key="f" m={m} books={m.finished} label={m.finished.length === 1 ? "Buch beendet" : "Bücher beendet"} />] : []),
    ...(m.started.length ? [<MonthSlide key="s" m={m} books={m.started} label={m.started.length === 1 ? "Buch angefangen" : "Bücher angefangen"} />] : []),
    <Fragment key="share">
      <div ref={ref} className="br-share">
        <div className="br-s-eyebrow">Mein Lesemonat</div>
        <div className="br-share-year">{m.label}</div>
        <div className="br-share-fan">
          {fan.map((b, i) => (
            <span key={b.id} className="br-share-book" style={{ transform: `rotate(${(i - (fan.length - 1) / 2) * 9}deg)`, zIndex: 10 - Math.abs(i - 1) }}>
              {data[b.id] || b.cover ? <img src={data[b.id] || b.cover || ""} alt="" /> : <Cover title={b.title} />}
            </span>
          ))}
        </div>
        <div className="br-share-stats">
          {m.finished.length > 0 && <div><b>{m.finished.length}</b>beendet</div>}
          {m.started.length > 0 && <div><b>{m.started.length}</b>angefangen</div>}
        </div>
        <div className="br-share-brand">PURL</div>
      </div>
      <span onClick={(e) => e.stopPropagation()}>
        <ShareImageButton target={ref} filename={`lesemonat-${m.key}.png`} version={Object.keys(data).join()} />
      </span>
    </Fragment>,
  ];
  return <Rueckblick label={`Monatsrückblick ${m.label}`} intro={pages[0]} entries={[]} steps={[]} extra={pages.slice(1)} hold={1} onClose={onClose} />;
}
