import { useEffect, useState } from "react";

import { cache, type NookApi } from "./api";
import { Blasen } from "./Blasen";
import { Buecher } from "./Buecher";
import { unrated } from "./buecher";
import { Einstellungen } from "./Einstellungen";
import { Empfehlungen, utc } from "./Empfehlungen";
import { Freigaben, Warten } from "./Freigaben";
import { Freunde } from "./Freunde";
import { Meldungen } from "./Meldungen";
import { Monitoring, Zeile } from "./Monitoring";
import { NeuBewerten } from "./NeuBewerten";
import { Willkommen } from "./Willkommen";
import { closeWelcome, ADMIN_USER, welcomeOpen } from "./willkommen";
import { FRIENDS_CHANGED, POLL_MS } from "./poll";
import type { Book, RecsRun } from "./types";

type Page = "buecher" | "neu" | "empfehlungen" | "freunde" | "einstellungen" | "admin" | "monitoring" | "freigaben";
const TITLES: Record<Page, string> = { buecher: "Bücher", neu: "Neu bewerten", empfehlungen: "Empfehlungen", freunde: "Freunde", einstellungen: "Einstellungen", admin: "Admin", monitoring: "Monitoring", freigaben: "Freigaben" };

const PAGES: Record<string, Page> = { "#neu-bewerten": "neu", "#empfehlungen": "empfehlungen", "#freunde": "freunde", "#einstellungen": "einstellungen", "#admin": "admin", "#monitoring": "monitoring", "#freigaben": "freigaben" };
export const pageOf = (hash: string): Page => PAGES[hash] ?? "buecher";

/** Kopfzeile mit Burger-Menü (Bücher, Freunde mit Zähler offener Anfragen, Einstellungen) und die Seite. */
export function App({ api }: { api: NookApi }) {
  const [page, setPage] = useState<Page>(() => pageOf(window.location.hash));
  const [menu, setMenu] = useState(false);
  const [requests, setRequests] = useState(0);
  const [home, setHome] = useState(0);
  const [welcome, setWelcome] = useState(welcomeOpen);
  const [admin, setAdmin] = useState(false);
  // Gerade registriert (Willkommens-Merker): erst mal Warteseite, bis /me etwas anderes sagt
  const [pending, setPending] = useState(welcomeOpen);
  const [approvals, setApprovals] = useState<number | null>(null);
  // Bücher, die noch auf Sterne warten: Menüpunkt, bis alle neu bewertet sind
  const [open, setOpen] = useState(() => unrated(cache.get<Book[]>("books") ?? []).length);
  const loadMe = () =>
    api.me().then((m) => {
      setAdmin(m.name.toLowerCase() === ADMIN_USER);
      setPending(!!m.pending);
      setApprovals(m.freigaben ?? null);
    }, () => undefined);
  useEffect(() => {
    void loadMe();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, page]);
  // Ab 900 px steht das Menü als Seitenleiste immer da (CSS blendet dann den Burger aus)
  const [wide, setWide] = useState(() => window.matchMedia("(min-width: 900px)").matches);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 900px)");
    const on = () => setWide(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  useEffect(() => {
    const onHash = () => setPage(pageOf(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => {
    const load = () => api.friends().then((f) => setRequests(f.incoming.length), () => undefined);
    void load();
    const timer = window.setInterval(() => document.visibilityState === "visible" && void load(), POLL_MS);
    document.addEventListener("visibilitychange", load);
    window.addEventListener(FRIENDS_CHANGED, load);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
      window.removeEventListener(FRIENDS_CHANGED, load);
    };
  }, [api, page]);

  // Logo/PURL: zurück auf „Heute“, neuer key schließt auch Suche, Blätter und Jahresmenü
  const goHome = (e: React.MouseEvent) => {
    e.preventDefault();
    window.location.hash = "#"; // vor dem Neuaufbau, sonst liest Bücher noch das alte Jahr
    setMenu(false);
    setHome((n) => n + 1);
    window.scrollTo(0, 0);
  };
  const brand = (cls: string) => (
    <a className={cls} href="#" onClick={goHome} aria-label="Zu Heute">
      <img className="topbar-mark" src="/mark.svg" alt="" />
      <span className="logo-text">PURL</span>
    </a>
  );

  if (pending)
    return (
      <div className="shell nook">
        <Warten onCheck={loadMe} />
        <Meldungen />
      </div>
    );
  if (welcome)
    return (
      <div className="shell nook">
        <Willkommen api={api} onDone={() => (closeWelcome(), setWelcome(false))} />
        <Meldungen />
      </div>
    );
  return (
    <div className="shell nook">
      <main className="main">
        <div className="content todo-content">
          {/* Menü, Titel und Rückblick-Knopf bleiben oben auf dem Glas stehen */}
          <header className="topbar">
            <button type="button" className={`icon-btn${menu ? " active" : ""}`} onClick={() => setMenu(!menu)} aria-label="Menü" aria-expanded={menu}>
              <i className={`bi ${menu ? "bi-x-lg" : "bi-list"}`} />
              {requests + (approvals ?? 0) > 0 && !menu && <span className="menu-dot">{requests + (approvals ?? 0)}</span>}
            </button>
            {brand("topbar-title")}
            <div id="topbar-slot" />
          </header>
          {(menu || wide) && (
            <>
              <button type="button" className="menu-backdrop" aria-label="Menü schließen" onClick={() => setMenu(false)} />
              <nav className="menu">
                {brand("menu-brand")}
                <a className={`side-link${page === "buecher" ? " active" : ""}`} href="#" onClick={() => setMenu(false)}>
                  <i className="bi bi-book" />
                  <span>Bücher</span>
                </a>
                {open > 0 && (
                  <a className={`side-link${page === "neu" ? " active" : ""}`} href="#neu-bewerten" onClick={() => setMenu(false)}>
                    <i className="bi bi-star-fill" />
                    <span>Neu bewerten</span>
                    <span className="count mono">{open}</span>
                  </a>
                )}
                <a className={`side-link${page === "freunde" ? " active" : ""}`} href="#freunde" onClick={() => setMenu(false)}>
                  <i className="bi bi-people-fill" />
                  <span>Freunde</span>
                  <span className="count mono">{requests || ""}</span>
                </a>
                {approvals !== null && (
                  <a className={`side-link${page === "freigaben" ? " active" : ""}`} href="#freigaben" onClick={() => setMenu(false)}>
                    <i className="bi bi-person-check" />
                    <span>Freigaben</span>
                    <span className="count mono">{approvals || ""}</span>
                  </a>
                )}
                <a className={`side-link${page === "einstellungen" ? " active" : ""}`} href="#einstellungen" onClick={() => setMenu(false)}>
                  <i className="bi bi-gear" />
                  <span>Einstellungen</span>
                </a>
                {admin && (
                  <a className={`side-link${page === "admin" || page === "monitoring" ? " active" : ""}`} href="#admin" onClick={() => setMenu(false)}>
                    <i className="bi bi-shield-lock" />
                    <span>Admin</span>
                  </a>
                )}
              </nav>
            </>
          )}
          {page !== "buecher" && (
            <div className="page-head">
              <h1>{TITLES[page]}</h1>
            </div>
          )}
          {page === "buecher" ? <Buecher key={home} api={api} onOpen={setOpen} /> : page === "neu" ? <NeuBewerten api={api} onOpen={setOpen} /> : page === "empfehlungen" ? <Empfehlungen api={api} /> : page === "freunde" ? (
            <Freunde api={api} />
          ) : page === "freigaben" ? (
            <Freigaben api={api} onChange={() => void loadMe()} />
          ) : page === "monitoring" ? (
            <Monitoring api={api} />
          ) : page === "admin" ? (
            <div className="monitor">
              <div className="monitor-card">
                <a className="monitor-link" href="#monitoring">
                  <Zeile icon="speedometer2" title="Monitoring" text="Nutzer, Kosten, Läufe" value={<i className="bi bi-chevron-right" />} />
                </a>
                <button type="button" className="monitor-link" onClick={() => setWelcome(true)}>
                  <Zeile icon="chat-heart" title="Willkommens-Interview starten" text="Zum Ausprobieren" value={<i className="bi bi-chevron-right" />} />
                </button>
                <a className="monitor-link" href="#empfehlungen">
                  <Zeile icon="stars" title="Empfehlungen ansehen" text="Deine aktuelle Liste" value={<i className="bi bi-chevron-right" />} />
                </a>
              </div>
              <LetzterLauf api={api} />
            </div>
          ) : (
            <Einstellungen api={api} />
          )}
          {/* Auf der Bücherseite hängen die Blasen an deren Liste, hier landet „Merken“ direkt im Speicher */}
          {page !== "buecher" && <Blasen api={api} />}
        </div>
      </main>
      <div className="statusbar-fill" aria-hidden="true" />
      <Meldungen />
    </div>
  );
}

/** Admin: was der letzte Empfehlungs-Lauf gekostet hat (zum Testen des Leseberaters). */
function LetzterLauf({ api }: { api: NookApi }) {
  const [run, setRun] = useState<RecsRun | null>(null);
  useEffect(() => {
    api.recsRun().then(setRun, () => undefined);
  }, [api]);
  if (!run?.at) return null;
  const s = run.stats;
  return (
    <p className="demo-run">
      Letzter Lauf {utc(run.at).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" })}:{" "}
      {s.count ?? 0} Empfehlungen aus {s.picks ?? 0} Vorschlägen, {s.model ?? "?"},{" "}
      {(s.usd ?? 0).toLocaleString("de-DE", { style: "currency", currency: "USD", maximumFractionDigits: 3 })} (
      {(s.tokens_in ?? 0).toLocaleString("de-DE")} Tokens rein, {(s.tokens_out ?? 0).toLocaleString("de-DE")} raus)
      . Raus: {s.not_found ?? 0} nicht bei der DNB, {s.known ?? 0} schon bekannt, {s.no_cover ?? 0} ohne Cover,{" "}
      {s.no_blurb ?? 0} ohne Klappentext, {s.later ?? 0} erscheint später.
      {run.error && <span className="demo-err"> Fehler: {run.error}</span>}
    </p>
  );
}
