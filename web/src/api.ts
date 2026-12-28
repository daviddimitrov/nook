import { idToken, logout } from "./auth";
import type { GoodreadsResult, GoodreadsRow } from "./goodreads";
import type { Book, BookNote, BookHit, CommonBook, Friends, FriendRating, LovedBook, MonitoringStatus, Partner, Person, RegalItem, Rec, RecGenres, RecsRun, Share, ShareKind, Reading } from "./types";

const TIMEOUT_MS = 30_000;

export class OfflineError extends Error {
  constructor() {
    super("Keine Verbindung");
  }
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Meldung des Servers (`{"message": …}`), wenn es eine gab. Wird so angezeigt. */
    readonly serverMessage: string | null = null,
  ) {
    super(message);
  }
}

/** Text für die Oberfläche: die Meldung des Servers, sonst der Ersatz. */
export function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError && err.serverMessage ? err.serverMessage : fallback;
}

function serverMessage(text: string): string | null {
  try {
    const m = (JSON.parse(text) as { message?: unknown }).message;
    return typeof m === "string" ? m : null;
  } catch {
    return null;
  }
}

const id = (s: string) => encodeURIComponent(s);

export type BookPatch = Partial<Pick<Book, "status" | "rating" | "cover" | "started" | "finished" | "crown" | "genre" | "pages" | "year" | "days" | "recIgnore" | "out">> & { again?: boolean };

export class NookApi {
  async request<T>(method: string, path: string, body?: unknown, retry = true): Promise<T> {
    let token: string | null;
    try {
      token = await idToken({ force: !retry });
    } catch {
      throw new OfflineError();
    }
    if (!token) {
      logout();
      throw new ApiError(401, "Nicht angemeldet");
    }
    let res: Response;
    try {
      res = await fetch(`/api${path}`, {
        method,
        headers: { authorization: `Bearer ${token}`, ...(body === undefined ? {} : { "content-type": "application/json" }) },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch {
      throw new OfflineError();
    }
    // Einmal mit frischem Token versuchen, danach abmelden
    if (res.status === 401 && retry) return this.request<T>(method, path, body, false);
    if (res.status === 401) logout();
    const text = await res.text();
    if (!res.ok) throw new ApiError(res.status, `${method} ${path}: ${res.status}`, serverMessage(text));
    return (text ? JSON.parse(text) : null) as T;
  }

  books = () => this.request<Book[]>("GET", "/books");
  searchBooks = (q: string, editions = false, page = 0) =>
    this.request<BookHit[]>("GET", `/books/search?q=${id(q)}${editions ? "&ausgaben=1" : ""}${page ? `&seite=${page}` : ""}`);
  bookByIsbn = (code: string) => this.request<BookHit[]>("GET", `/books/isbn?code=${id(code)}`);
  scanCover = (image: string) => this.request<BookHit[]>("POST", "/books/scan", { image });
  notePhoto = (image: string) => this.request<{ text: string; page: number | null }>("POST", "/notes/foto", { image });
  regalFoto = (image: string) => this.request<Reading[]>("POST", "/regal/foto", { image });
  regal = () => this.request<RegalItem[]>("GET", "/regal");
  regalAdd = (items: { title: string; author: string; hit: BookHit | null }[]) => this.request<RegalItem[]>("POST", "/regal", { items });
  regalSet = (itemId: string, patch: { status?: RegalItem["status"] | null; rating?: number; year?: number; hit?: BookHit }) =>
    this.request<RegalItem>("PUT", `/regal/${id(itemId)}`, patch);
  regalDrop = () => this.request<null>("DELETE", "/regal");
  regalFinish = async () => (await this.request<{ imported: number }>("POST", "/regal/fertig")).imported;
  goodreads = (rows: (GoodreadsRow & { hit?: BookHit })[]) =>
    this.request<{ title: string; author: string; status: "gelesen" | "lese" | "merk"; result: GoodreadsResult; hit?: BookHit }[]>("POST", "/goodreads", { rows });
  addBook = (hit: BookHit, status: "merk" | "lese") => this.request<Book>("POST", "/books", { ...hit, status });
  welcomeBooks = (genres: string[], start: number, n: number) =>
    this.request<{ books: BookHit[]; next: number | null }>("GET", `/willkommen?genres=${id(genres.join("|"))}&ab=${start}&n=${n}`);
  blurb = async (bookId: string, title: string, author: string) =>
    (await this.request<{ blurb: string | null }>("GET", `/blurb?id=${id(bookId)}&title=${id(title)}&author=${id(author)}`)).blurb;
  updateBook = (bookId: string, patch: BookPatch) => this.request<Book>("PUT", `/books/${id(bookId)}`, patch);
  deleteBook = (bookId: string) => this.request<null>("DELETE", `/books/${id(bookId)}`);
  notes = (bookId: string) => this.request<BookNote[]>("GET", `/books/${id(bookId)}/notes`);
  allNotes = () => this.request<BookNote[]>("GET", "/notes");
  saveNote = ({ bookId, id: noteId, quote, text, page }: BookNote) =>
    this.request<BookNote>("PUT", `/books/${id(bookId)}/notes/${id(noteId)}`, { quote, text, page });
  deleteNote = (bookId: string, noteId: string) => this.request<null>("DELETE", `/books/${id(bookId)}/notes/${id(noteId)}`);
  booksTogether = (year: number | "alle") => this.request<Partner[]>("GET", `/books/together?year=${year}`);
  bookCover = async (url: string) => (await this.request<{ data: string }>("GET", `/books/cover?url=${id(url)}`)).data;

  recs = () => this.request<Rec[]>("GET", "/recs");
  recsRun = () => this.request<RecsRun>("GET", "/recs/lauf");
  takeRec = (recId: string) => this.request<Book>("POST", `/recs/${id(recId)}/merk`);
  rejectRec = (recId: string) => this.request<null>("POST", `/recs/${id(recId)}/nein`);

  /** pending: Konto wartet auf Freigabe. freigaben: offene Freigaben, nur für den Admin. */
  me = () => this.request<{ name: string; avatar: string; recGenres?: RecGenres; pending?: boolean; freigaben?: number }>("GET", "/me");
  monitoring = () => this.request<MonitoringStatus>("GET", "/monitoring");
  approvals = () => this.request<{ id: string; name: string; by: string; at: string }[]>("GET", "/freigaben");
  approve = (user: string) => this.request<null>("POST", `/freigaben/${id(user)}`);
  reject = (user: string) => this.request<null>("DELETE", `/freigaben/${id(user)}`);
  setRecGenres = (recGenres: RecGenres) => this.request<null>("PUT", "/me", { recGenres });
  setAvatar = (avatar: string) => this.request<null>("PUT", "/me", { avatar });
  /** Konto und alle Daten unwiderruflich löschen; der Server prüft das Passwort. */
  deleteAccount = (password: string) => this.request<null>("DELETE", "/me", { password });
  /** Immer ein neuer Link, 14 Tage gültig; frühere bleiben gültig. */
  newInvite = async () => (await this.request<{ invite: string }>("POST", "/invite")).invite;
  findUser = (name: string) => this.request<Person & { state: "none" | "friend" | "out" | "in" }>("GET", `/users?name=${id(name)}`);
  friends = () => this.request<Friends>("GET", "/friends");
  common = (friend: string) => this.request<CommonBook[]>("GET", `/friends/${id(friend)}/common`);
  bookFriends = (bookId: string) => this.request<FriendRating[]>("GET", `/books/${id(bookId)}/friends`);
  /** Bücher des Freunds ohne Titel und Cover, nur für die Lese-DNA */
  friendDna = (friend: string) => this.request<Partial<Book>[]>("GET", `/friends/${id(friend)}/dna`);

  loved = (friend: string) => this.request<LovedBook[]>("GET", `/friends/${id(friend)}/loved`);
  removeFriend = (friend: string) => this.request<null>("DELETE", `/friends/${id(friend)}`);
  sendRequest = (to: string) => this.request<{ state: "out" | "friend" }>("POST", "/requests", { id: to });
  acceptRequest = (from: string) => this.request<null>("POST", `/requests/${id(from)}/accept`);
  dropRequest = (other: string) => this.request<null>("DELETE", `/requests/${id(other)}`);
  shares = () => this.request<Share[]>("GET", "/shares");
  share = (bookId: string, kind: Exclude<ShareKind, "herz">, to: string[]) => this.request<{ sent: number }>("POST", "/shares", { bookId, kind, to });
  dismissShare = (shareId: string) => this.request<null>("DELETE", `/shares/${id(shareId)}`);
  pushKey = async () => (await this.request<{ key: string }>("GET", "/push/key")).key;
  pushSave = (sub: PushSubscriptionJSON) => this.request<null>("POST", "/push", sub);
  pushDrop = (endpoint: string) => this.request<null>("DELETE", "/push", { endpoint });
  pushTest = async () => (await this.request<{ sent: number }>("POST", "/push/test")).sent;
  heartShare = (shareId: string) => this.request<null>("POST", `/shares/${id(shareId)}/heart`);
}

/** Letzter Stand im localStorage, damit die App sofort etwas zeigt. */
export const cache = {
  get<T>(key: string): T | null {
    try {
      const raw = window.localStorage.getItem(`nook.${key}`);
      return raw ? (JSON.parse(raw) as T) : null;
    } catch {
      return null;
    }
  },
  set(key: string, value: unknown): void {
    try {
      window.localStorage.setItem(`nook.${key}`, JSON.stringify(value));
    } catch {
      /* voll oder gesperrt: dann eben ohne */
    }
  },
};
