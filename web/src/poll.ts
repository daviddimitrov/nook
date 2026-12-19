/** So oft fragt die offene App nach neuen Blasen und Anfragen (ms). Beim Zurückkehren in die App gleich. */
export const POLL_MS = 15000;

/** Anfrage angenommen/abgelehnt, Freund entfernt: Zähler im Menü und Blasen laden sofort neu. */
export const FRIENDS_CHANGED = "nook-friends";
export const friendsChanged = () => window.dispatchEvent(new Event(FRIENDS_CHANGED));
