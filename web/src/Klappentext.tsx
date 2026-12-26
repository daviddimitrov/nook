import { useEffect, useRef, useState } from "react";

import type { NookApi } from "./api";

/** Karte mit drei Zeilen Klappentext und „Weiterlesen“. Ohne Text erscheint nichts; fallback: Text aus der Suche. */
export function Klappentext({ api, id, title, author, fallback }: { api: NookApi; id: string; title: string; author: string; fallback?: string | null }) {
  const [text, setText] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [long, setLong] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    let stale = false;
    setText(null);
    setOpen(false);
    const done = (t?: string | null) => {
      if (!stale) setText(t || fallback || null);
    };
    api.blurb(id, title, author).then(done, () => done());
    return () => {
      stale = true;
    };
  }, [api, id, title, author, fallback]);

  useEffect(() => {
    const p = ref.current;
    if (p) setLong(p.scrollHeight > p.clientHeight + 1);
  }, [text]);

  if (!text) return null;
  return (
    <button type="button" className={`blurb${open ? " open" : ""}`} aria-expanded={long ? open : undefined} onClick={() => long && setOpen(!open)}>
      <b>Klappentext</b>
      <span ref={ref} className="blurb-text">{text}</span>
      {long && <span className="blurb-more">{open ? "Zuklappen ▴" : "Weiterlesen ▾"}</span>}
    </button>
  );
}
