/** Bedeutung der Stufen (Davids Wahl 28.12.): 1 bis 5 Sterne, 0 = abgebrochen. */
export const STUFEN: { name: string; text: string }[] = [
  { name: "Abgebrochen", text: "" },
  { name: "Geht so", text: "War nicht meins" },
  { name: "Okay", text: "Kann man lesen" },
  { name: "Gut", text: "Gern gelesen" },
  { name: "Sehr gut", text: "Empfehle ich weiter" },
  { name: "Lieblingsbuch", text: "Vergesse ich nie" },
];

/** 1 bis 5 Sterne, 0 = abgebrochen. */
export function Stars({ rating, big = false }: { rating: number; big?: boolean }) {
  if (rating === 0)
    return (
      <span className={`stars broken${big ? " big" : ""}`} aria-label="abgebrochen">
        <i className="bi bi-bookmark-x-fill" />
      </span>
    );
  return (
    <span className={`stars${big ? " big" : ""}`} aria-label={`${rating} von 5 Sternen`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <i key={n} className={`bi ${n <= rating ? "bi-star-fill" : "bi-star"}`} />
      ))}
    </span>
  );
}

/** Bewerten: alle Stufen mit Beschreibung untereinander, ein Tipp wählt. */
export function StarList({ rating, disabled, onRate }: { rating?: number | null; disabled?: boolean; onRate: (n: number) => void }) {
  return (
    <div className="star-list">
      {[5, 4, 3, 2, 1].map((n) => (
        <button key={n} type="button" className={rating === n ? "on" : ""} aria-pressed={rating === n} disabled={disabled} onClick={() => onRate(n)}>
          <Stars rating={n} />
          <span>
            <b>{STUFEN[n].name}</b>
            <small>{STUFEN[n].text}</small>
          </span>
        </button>
      ))}
      <button type="button" className={`star-abort${rating === 0 ? " on" : ""}`} aria-pressed={rating === 0} disabled={disabled} onClick={() => onRate(0)}>
        Abgebrochen
      </button>
    </div>
  );
}
