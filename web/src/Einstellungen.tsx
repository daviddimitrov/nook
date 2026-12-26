import { useEffect, useState, type FormEvent } from "react";

import type { NookApi } from "./api";
import { cache, errorText } from "./api";
import { Avatar, AvatarPicker } from "./Avatar";
import { logout, userName } from "./auth";
import { GENRES, booksCsv, recommendPrompt } from "./buecher";
import { Goodreads } from "./Goodreads";
import { PasswordInput } from "./Login";
import { notify } from "./meldungen";
import { PushToggle } from "./PushToggle";
import type { Book, RecGenres } from "./types";

/** Bücher als CSV-Datei herunterladen. */
async function downloadCsv(api: NookApi): Promise<void> {
  const [books, notes] = await Promise.all([api.books(), api.allNotes()]);
  const url = URL.createObjectURL(new Blob([booksCsv(books, notes)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `purl-buecher-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Pop-up „Konto löschen“: Passwort nötig, vorher CSV herunterladen (an). */
function DeleteAccount({ api, onClose }: { api: NookApi; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const [withCsv, setWithCsv] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (withCsv) await downloadCsv(api);
      await api.deleteAccount(password);
      Object.keys(localStorage)
        .filter((k) => k.startsWith("nook."))
        .forEach((k) => localStorage.removeItem(k));
      logout();
    } catch (err) {
      setError(errorText(err, "Löschen hat nicht geklappt."));
      setBusy(false);
    }
  };
  return (
    <div className="dlg-back" onClick={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <form className="dlg delete-sheet" role="alertdialog" aria-modal="true" aria-labelledby="del-t" onSubmit={(e) => void submit(e)}>
        <div className="dlg-t" id="del-t">Konto löschen?</div>
        <p className="dlg-x">Alle deine Bücher, Freundschaften und geteilten Blasen sind danach weg. Das lässt sich nicht rückgängig machen.</p>
        <label className="field">
          <span>Passwort</span>
          <PasswordInput value={password} onChange={setPassword} autoComplete="current-password" />
        </label>
        <label className="delete-csv">
          <input type="checkbox" checked={withCsv} onChange={(e) => setWithCsv(e.target.checked)} /> Vorher meine Bücher als CSV herunterladen
        </label>
        {error && <div className="small error-text">{error}</div>}
        <div className="dlg-btns">
          <button type="button" className="btn" onClick={onClose} disabled={busy}>Abbrechen</button>
          <button type="submit" className="btn dlg-ok" disabled={busy || !password}>{busy ? "Wird gelöscht …" : "Löschen"}</button>
        </div>
      </form>
    </div>
  );
}

/** Einstellungen: Profilbild, Mitteilungen, Prompt für das nächste Buch, CSV, Goodreads-Import, Abmelden, Konto löschen. */
export function Einstellungen({ api }: { api: NookApi }) {
  // Letztes Profilbild aus dem Speicher, damit es nicht nachlädt
  const [avatar, setAvatar] = useState<string | null>(() => cache.get<string>("avatar"));
  const [picking, setPicking] = useState(false);
  const [copied, setCopied] = useState("");
  const [csv, setCsv] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [goodreads, setGoodreads] = useState(false);
  const [genres, setGenres] = useState<RecGenres | null>(null);
  useEffect(() => {
    api.me().then((m) => {
      setAvatar(m.avatar);
      cache.set("avatar", m.avatar);
      setGenres(m.recGenres ?? {});
    }, () => undefined);
  }, [api]);

  // Tippen wechselt: mag ich, neutral, nie empfehlen
  const cycle = (g: string) => {
    if (!genres) return;
    const { [g]: now, ...next } = genres;
    if (!now) next[g] = "love";
    else if (now === "love") next[g] = "no";
    setGenres(next);
    api.setRecGenres(next).catch(() => notify("Konnte nicht gespeichert werden", "e"));
  };

  const pick = (id: string) => {
    setAvatar(id);
    cache.set("avatar", id);
    setPicking(false);
    notify("Neuer Look");
    api.setAvatar(id).catch(() => notify("Konnte nicht gespeichert werden", "e"));
  };
  const copyPrompt = async () => {
    try {
      const books = await api.books().catch(() => cache.get<Book[]>("books") ?? []);
      await navigator.clipboard.writeText(recommendPrompt(books));
      setCopied("Kopiert, jetzt in Claude einfügen");
    } catch {
      setCopied("Kopieren hat nicht geklappt");
    }
  };

  return (
    <section className="settings">
      <button type="button" className="settings-me" onClick={() => setPicking(!picking)} aria-expanded={picking}>
        <Avatar id={avatar} size="l" />
        <b>{userName()}</b>
        <small>Profilbild ändern</small>
      </button>
      {picking && <AvatarPicker value={avatar} onPick={pick} />}

      <div className="section-head static">
        <span>Mitteilungen</span>
        <span className="rule" />
      </div>
      <PushToggle api={api} />

      <div className="section-head static">
        <span>Lesen</span>
        <span className="rule" />
      </div>
      <button type="button" className="btn settings-btn" onClick={() => void copyPrompt()}>
        <i className={`bi ${copied ? "bi-clipboard-check" : "bi-stars"}`} /> {copied || "Prompt fürs nächste Buch kopieren"}
      </button>

      <button
        type="button"
        className="btn settings-btn"
        onClick={() => downloadCsv(api).then(() => setCsv(""), () => setCsv("Herunterladen hat nicht geklappt"))}
      >
        <i className="bi bi-filetype-csv" /> {csv || "Meine Bücher als CSV herunterladen"}
      </button>
      <button type="button" className="btn settings-btn" onClick={() => setGoodreads(true)}>
        <i className="bi bi-box-arrow-in-down" /> Bücher von Goodreads importieren
      </button>
      {goodreads && <Goodreads api={api} onClose={() => setGoodreads(false)} />}

      <div className="section-head static">
        <span>Genres für Empfehlungen</span>
        <span className="rule" />
      </div>
      <div className="small muted">Tippen wechselt: ♥ mag ich · neutral · ✕ nie empfehlen</div>
      <div className="rec-genres">
        {GENRES.map((g) => (
          <button key={g} type="button" className={`rec-genre ${genres?.[g] ?? ""}`} disabled={!genres} onClick={() => cycle(g)}>
            {genres?.[g] === "love" && <i className="bi bi-heart-fill" />}
            {genres?.[g] === "no" && <i className="bi bi-x-lg" />}
            {g}
          </button>
        ))}
      </div>

      <div className="section-head static">
        <span>Konto</span>
        <span className="rule" />
      </div>
      <button type="button" className="btn settings-btn danger-btn" onClick={logout}>
        <i className="bi bi-box-arrow-right" /> Abmelden
      </button>
      <button type="button" className="btn settings-btn danger-btn" onClick={() => setDeleting(true)}>
        <i className="bi bi-trash3" /> Konto löschen
      </button>
      {deleting && <DeleteAccount api={api} onClose={() => setDeleting(false)} />}
    </section>
  );
}
