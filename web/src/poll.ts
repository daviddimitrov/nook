/** So oft fragt die offene App nach neuen Blasen und Anfragen (ms). Beim Zurückkehren in die App gleich. */
export const POLL_MS = 15000;

/** Anfrage angenommen/abgelehnt, Freund entfernt: Zähler im Menü und Blasen laden sofort neu. */
export const FRIENDS_CHANGED = "nook-friends";
export const friendsChanged = () => window.dispatchEvent(new Event(FRIENDS_CHANGED));

/** Regal-Stapel hat sich geändert (Blase neu laden) bzw. soll als Wizard aufgehen; Bücherliste hat sich geändert (neu laden). */
export const REGAL_CHANGED = "purl-regal";
export const REGAL_OPEN = "purl-regal-open";
export const BOOKS_CHANGED = "purl-books";
export const fire = (name: string) => window.dispatchEvent(new Event(name));

/** Buch gleich bewerten: auf die Bücherseite wechseln, dort öffnet sich seine Buchseite mit den Sternen. */
export const RATE_BOOK = "purl-rate";
let toRate: string | null = null;
export const takeRate = () => {
  const id = toRate;
  toRate = null;
  return id;
};
export const rateLater = (id: string) => {
  toRate = id;
  window.location.hash = "#";
  fire(RATE_BOOK);
};
