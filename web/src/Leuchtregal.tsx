import { useLayoutEffect, useRef, type CSSProperties } from "react";

import { SHELVES } from "./buecher";
import { Cover } from "./BuecherRueckblick";
import { reducedMotion } from "./motion";
import { Stars } from "./Sterne";
import type { Book } from "./types";

// shortcut: höchstens 24 Cover je Brett (Lebenswerk), die Zahl daneben stimmt trotzdem
const MAX = 24;
/** Je Stufe 1 bis 5: Flugzeit eines Covers, Abstand zum nächsten und Obergrenze aller Abstände (ms). Wird je Stern langsamer (Davids Wunsch). */
const FLY = [0, 1400, 1800, 2300, 3000, 4200];
const GAP = [0, 150, 200, 260, 380, 700];
const GAPS = [0, 600, 900, 1300, 1800, 2800];

/** Rückblick: Regal mit einem Brett je Stufe. Die Cover fliegen Stufe für Stufe ins Bild und landen auf ihrem Brett, Lieblingsbücher zuletzt. */
export function Leuchtregal({ title, books }: { title: string; books: Book[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const boards = SHELVES.filter((s) => (s.rating ?? 0) > 0)
    .map((s) => ({ name: s.name, rating: s.rating as number, books: books.filter((b) => b.rating === s.rating) }))
    .filter((s) => s.books.length);
  const aborted = books.filter((b) => b.rating === 0).length;
  useLayoutEffect(() => {
    const el = ref.current;
    const stage = el?.closest(".br-story")?.getBoundingClientRect();
    if (!el || !stage || reducedMotion() || !el.animate) return;
    const anims: Animation[] = [];
    const run = (x: Element, frames: Keyframe[], delay: number, duration: number, fill: FillMode = "both") => anims.push(x.animate(frames, { delay, duration, fill }));
    const cx = stage.x + stage.width / 2;
    const cy = stage.y + 340;
    let t = 500;
    for (const { rating: n } of [...boards].reverse()) {
      const board = el.querySelector(`[data-n="${n}"]`) as HTMLElement;
      const covers = [...board.querySelectorAll<HTMLElement>(".lr-row .book-cover")];
      const gap = Math.min(GAP[n], GAPS[n] / covers.length);
      const end = t + FLY[n] + gap * (covers.length - 1);
      run(el.querySelector(`[data-word="${n}"]`) as Element, [{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none", offset: 0.2 }, { opacity: 1, offset: 0.65 }, { opacity: 0, transform: "scale(1.15)" }], t, end - t);
      covers.forEach((c, i) => {
        const r = c.getBoundingClientRect();
        const dx = cx - r.x - r.width / 2;
        const dy = cy - r.y - r.height / 2;
        const side = i % 2 ? 1 : -1;
        const k = (n === 5 ? 160 : 120) / r.width;
        const spread = (i - (covers.length - 1) / 2) * Math.min(40, 200 / covers.length);
        const at = (x: number, y: number, deg: number) => `translate(${dx + x}px, ${dy + y}px) scale(${k}) rotate(${side * deg}deg)`;
        run(
          c,
          [
            { transform: at(side * 420, -60, 40), easing: "cubic-bezier(.15,.8,.3,1)" },
            { transform: at(spread, 0, -6), offset: 0.45, easing: "ease-in-out" },
            { transform: at(spread * 1.15, -6, -3), offset: n === 5 ? 0.68 : 0.58, easing: "cubic-bezier(.5,0,.2,1.25)" },
            { transform: "none" },
          ],
          t + i * gap,
          FLY[n],
        );
        // Finale: Lieblingsbücher leuchten nacheinander auf
        if (n === 5) run(c, [{}, { boxShadow: "0 0 60px 14px var(--glow)" }, {}], end + i * 90, 1400, "none");
      });
      run(board.querySelector(".lr-name") as Element, [{ opacity: 0 }, { opacity: 1 }], end - 150, 300);
      t = end + 60;
    }
    return () => anims.forEach((a) => a.cancel());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div ref={ref} className="lr">
      <div className="br-s-eyebrow">{title}</div>
      {boards.map((s) => (
        <div key={s.rating} className="lr-word" data-word={s.rating} aria-hidden="true">
          <Stars rating={s.rating} big />
          <b>{s.name}</b>
        </div>
      ))}
      {boards.map((s) => (
        <div key={s.rating} data-n={s.rating} className={`lr-board n${s.rating}`} style={{ "--z": s.rating } as CSSProperties}>
          <div className="lr-row">
            {s.books.slice(0, MAX).map((b) => (
              <span key={b.id}>
                <Cover src={b.cover} title={b.title} eager />
              </span>
            ))}
          </div>
          <div className="lr-name">
            {s.name} · {s.books.length}
          </div>
        </div>
      ))}
      {aborted > 0 && <div className="lr-aborted">{aborted} abgebrochen</div>}
    </div>
  );
}
