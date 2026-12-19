import { useEffect, useState } from "react";

import type { NookApi } from "./api";
import { Buecher } from "./Buecher";
import { Einstellungen } from "./Einstellungen";
import { Empfehlungen } from "./Empfehlungen";
import { Freunde } from "./Freunde";
import { POLL_MS } from "./poll";

type Page = "buecher" | "empfehlungen" | "freunde" | "einstellungen";
const TITLES: Record<Page, string> = { buecher: "Bücher", empfehlungen: "Empfehlungen", freunde: "Freunde", einstellungen: "Einstellungen" };

const PAGES: Record<string, Page> = { "#empfehlungen": "empfehlungen", "#freunde": "freunde", "#einstellungen": "einstellungen" };
export const pageOf = (hash: string): Page => PAGES[hash] ?? "buecher";

/** Kopfzeile mit Burger-Menü (Bücher, Freunde mit Zähler offener Anfragen, Einstellungen) und die Seite. */
export function App({ api }: { api: NookApi }) {
  const [page, setPage] = useState<Page>(() => pageOf(window.location.hash));
  const [menu, setMenu] = useState(false);
  const [requests, setRequests] = useState(0);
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
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [api, page]);

  return (
    <div className="shell nook">
      <main className="main">
        <div className="content todo-content">
          <header className="topbar">
            <button type="button" className={`icon-btn${menu ? " active" : ""}`} onClick={() => setMenu(!menu)} aria-label="Menü" aria-expanded={menu}>
              <i className={`bi ${menu ? "bi-x-lg" : "bi-list"}`} />
              {requests > 0 && !menu && <span className="menu-dot">{requests}</span>}
            </button>
            <div className="topbar-title"><img className="topbar-mark" src="/mark.svg" alt="" /><span className="logo-text">PURL</span></div>
            <div id="topbar-slot" />
          </header>
          {menu && (
            <>
              <button type="button" className="menu-backdrop" aria-label="Menü schließen" onClick={() => setMenu(false)} />
              <nav className="menu">
                <a className={`side-link${page === "buecher" ? " active" : ""}`} href="#" onClick={() => setMenu(false)}>
                  <i className="bi bi-book" />
                  <span>Bücher</span>
                </a>
                <a className={`side-link${page === "empfehlungen" ? " active" : ""}`} href="#empfehlungen" onClick={() => setMenu(false)}>
                  <i className="bi bi-stars" />
                  <span>Empfehlungen</span>
                </a>
                <a className={`side-link${page === "freunde" ? " active" : ""}`} href="#freunde" onClick={() => setMenu(false)}>
                  <i className="bi bi-people-fill" />
                  <span>Freunde</span>
                  <span className="count mono">{requests || ""}</span>
                </a>
                <a className={`side-link${page === "einstellungen" ? " active" : ""}`} href="#einstellungen" onClick={() => setMenu(false)}>
                  <i className="bi bi-gear" />
                  <span>Einstellungen</span>
                </a>
              </nav>
            </>
          )}
          {page !== "buecher" && (
            <div className="page-head">
              <h1>{TITLES[page]}</h1>
            </div>
          )}
          {page === "buecher" ? <Buecher api={api} /> : page === "empfehlungen" ? <Empfehlungen api={api} /> : page === "freunde" ? <Freunde api={api} /> : <Einstellungen api={api} />}
        </div>
      </main>
    </div>
  );
}
