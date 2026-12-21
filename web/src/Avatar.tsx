/** Profilbilder: 36 Neon-Bilder in public/avatare/01.webp … 36.webp. Die Ids gelten auch im Backend (`freunde.AVATARS`). */
const NAMES = [
  "Buch", "Ring", "Feder", "Lesezeichen", "Drache", "Phönix",
  "Burg", "Hexenhut", "Fuchs", "Eule", "Hirsch", "Bücherkatze",
  "Masken", "Krone", "Laterne", "Schlüssel", "Kompass", "Fernrohr",
  "Segelschiff", "Baum", "Schwert", "Astronaut", "Herz", "Lupe",
  "Geist", "Büste", "Faultier", "Blitz", "Tee", "Kopfhörer",
  "Motte", "Kerze", "Rabe", "Hase", "Wal", "Pfeife",
];
export const AVATARS = NAMES.map((name, i) => ({ id: String(i + 1).padStart(2, "0"), name }));

/** Benutzernamen sind klein geschrieben, angezeigt werden sie mit großem Anfangsbuchstaben. */
export const gross = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);

/** Bild einer Person; ohne gültige Id ein Standardbild. */
export function Avatar({ id, size = "m", selected = false, ring }: { id?: string | null; size?: "xs" | "s" | "m" | "l"; selected?: boolean; ring?: "me" | "fr" }) {
  const a = AVATARS.find((x) => x.id === id) ?? AVATARS[0];
  return <img className={`avatar ${size}${selected ? " sel" : ""}${ring ? ` ring-${ring}` : ""}`} src={`/avatare/${a.id}.webp`} alt={a.name} draggable={false} />;
}

/** Auswahl aus allen Bildern. */
export function AvatarPicker({ value, onPick }: { value: string | null; onPick: (id: string) => void }) {
  return (
    <div className="avatar-grid" role="radiogroup" aria-label="Profilbild">
      {AVATARS.map((a) => (
        <button key={a.id} type="button" role="radio" aria-checked={value === a.id} aria-label={a.name} className="avatar-pick" onClick={() => onPick(a.id)}>
          <Avatar id={a.id} size="l" selected={value === a.id} />
        </button>
      ))}
    </div>
  );
}
