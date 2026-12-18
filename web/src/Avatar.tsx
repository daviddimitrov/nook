import type { ReactNode } from "react";

/** Profilbilder: zwölf Neon-Symbole aus Büchern. Die Ids gelten auch im Backend (`freunde.AVATARS`). */
export const AVATARS: { id: string; name: string; shape: ReactNode }[] = [
  { id: "hut", name: "Zylinderhut", shape: <><path d="M7 16V6h10v10" /><path d="M3.5 16.5h17" /><path d="M7 13h10" /></> },
  { id: "hexe", name: "Hexenhut", shape: <><path d="M12 3l5 12H7z" /><path d="M3.5 17c5 2 12 2 17 0" /><path d="M9.5 10.5h5" /></> },
  { id: "tee", name: "Teetasse", shape: <><path d="M5 9h11v5a5 5 0 0 1 -5 5h-1a5 5 0 0 1 -5 -5z" /><path d="M16 10.5h1.5a2.5 2.5 0 0 1 0 5h-1.5" /><path d="M9 3.5c-1 1 1 2 0 3M13 3.5c-1 1 1 2 0 3" /></> },
  { id: "hase", name: "Kaninchen", shape: <><path d="M9 11C7.5 5 8 3 9.5 3S12 6 11.5 11" /><path d="M13 11c.5-5 1.5-8 3-8s1.5 2 .5 8" /><ellipse cx="12.5" cy="15" rx="5.5" ry="5" /><path d="M10.5 15h.01M14.5 15h.01" /></> },
  { id: "rose", name: "Rose", shape: <><path d="M12 4c-3 0-5 2-5 4.5S9 13 12 13s5-2 5-4.5S15 4 12 4z" /><path d="M12 7.5c-1.2 0-2 .8-2 1.7" /><path d="M12 13v8" /><path d="M12 17c-2.5 0-4-1-4.5-3M12 18.5c2.2 0 3.6-.8 4.2-2.4" /></> },
  { id: "fuchs", name: "Fuchs", shape: <><path d="M4 4l5 4h6l5-4v8c0 4.5-3.5 8-8 8s-8-3.5-8-8z" /><path d="M9.5 12h.01M14.5 12h.01" /><path d="M10.5 16h3l-1.5 1.5z" /></> },
  { id: "feder", name: "Feder", shape: <><path d="M20.2 3.8c-5-.5-10 2-12 6.5L6 17l-2.5 3.5" /><path d="M20.2 3.8c.5 5-2 10-6.5 12L7 18" /><path d="M8.5 15.5h7" /></> },
  { id: "schluessel", name: "Schlüssel", shape: <><circle cx="8" cy="15" r="4.5" /><path d="M11.2 11.8L20 3" /><path d="M16.5 6.5l3 3M14 9l2 2" /></> },
  { id: "mond", name: "Mond", shape: <><path d="M19 14.5A8 8 0 0 1 9.5 5 8 8 0 1 0 19 14.5z" /><path d="M17 4v3M15.5 5.5h3" /></> },
  { id: "lupe", name: "Lupe", shape: <><circle cx="10.5" cy="10.5" r="6" /><path d="M15 15l5.5 5.5" /><path d="M8 9.5a3 3 0 0 1 2.5-2" /></> },
  { id: "burg", name: "Burg", shape: <><path d="M4 20V8h3V5h2v3h2V5h2v3h2V5h2v3h3v12z" /><path d="M10.5 20v-5a1.5 1.5 0 0 1 3 0v5" /></> },
  { id: "drache", name: "Drache", shape: <><path d="M3 17c3 3 8 3 11 0 2.5-2.5 2-6-1-7 1-3 4-4.5 7-3-1 2-1 3.5 0 4.5 1.5 1.5 1 4-1 5.5" /><path d="M13 10l-3-2 .5 3.5" /><path d="M17.5 8.5h.01" /></> },
];

/** Neonfarben; Türkis ist der Standard und steht ohne Suffix im Backend ("hase.pink"). */
export const COLORS = [
  { id: "", name: "Türkis", hex: "#6BF5E0" },
  { id: "pink", name: "Pink", hex: "#FF6FC0" },
  { id: "lila", name: "Lila", hex: "#A08CFF" },
  { id: "gold", name: "Gold", hex: "#FFC24D" },
  { id: "blau", name: "Blau", hex: "#4DA6FF" },
];

export const splitAvatar = (value?: string | null) => {
  const [base, color = ""] = (value ?? "").split(".");
  return { base, color };
};

/** Bild einer Person; ohne gültige Id ein Standardbild. */
export function Avatar({ id, size = "m", selected = false }: { id?: string | null; size?: "s" | "m" | "l"; selected?: boolean }) {
  const { base, color } = splitAvatar(id);
  const a = AVATARS.find((x) => x.id === base) ?? AVATARS[8];
  return (
    <span className={`avatar ${size}${selected ? " sel" : ""}${color ? ` c-${color}` : ""}`} role="img" aria-label={a.name}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {a.shape}
      </svg>
    </span>
  );
}

/** Auswahl aus allen zwölf Bildern plus fünf Neonfarben. */
export function AvatarPicker({ value, onPick }: { value: string | null; onPick: (id: string) => void }) {
  const { base, color } = splitAvatar(value);
  const join = (b: string, c: string) => (c ? `${b}.${c}` : b);
  return (
    <>
      <div className="avatar-colors" role="radiogroup" aria-label="Neonfarbe">
        {COLORS.map((c) => (
          <button key={c.id} type="button" role="radio" aria-checked={color === c.id} aria-label={c.name} className="avatar-color" style={{ background: c.hex, color: c.hex }} onClick={() => onPick(join(base || AVATARS[0].id, c.id))} />
        ))}
      </div>
      <div className="avatar-grid" role="radiogroup" aria-label="Profilbild">
        {AVATARS.map((a) => (
          <button key={a.id} type="button" role="radio" aria-checked={base === a.id} aria-label={a.name} className="avatar-pick" onClick={() => onPick(join(a.id, color))}>
            <Avatar id={join(a.id, color)} size="l" selected={base === a.id} />
            <small>{a.name}</small>
          </button>
        ))}
      </div>
    </>
  );
}
