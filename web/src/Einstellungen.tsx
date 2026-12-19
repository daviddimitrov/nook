import { useEffect, useState } from "react";

import type { NookApi } from "./api";
import { cache } from "./api";
import { Avatar, AvatarPicker } from "./Avatar";
import { logout, userName } from "./auth";
import { recommendPrompt } from "./buecher";
import { notify } from "./meldungen";
import { PushToggle } from "./PushToggle";
import type { Book } from "./types";

/** Einstellungen: Profilbild, Mitteilungen, Prompt für das nächste Buch, Abmelden. */
export function Einstellungen({ api }: { api: NookApi }) {
  // Letztes Profilbild aus dem Speicher, damit es nicht nachlädt
  const [avatar, setAvatar] = useState<string | null>(() => cache.get<string>("avatar"));
  const [picking, setPicking] = useState(false);
  const [copied, setCopied] = useState("");
  useEffect(() => {
    api.me().then((m) => {
      setAvatar(m.avatar);
      cache.set("avatar", m.avatar);
    }, () => undefined);
  }, [api]);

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

      <div className="section-head static">
        <span>Konto</span>
        <span className="rule" />
      </div>
      <button type="button" className="btn settings-btn danger-btn" onClick={logout}>
        <i className="bi bi-box-arrow-right" /> Abmelden
      </button>
    </section>
  );
}
