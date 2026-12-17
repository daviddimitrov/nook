import { useEffect, useState } from "react";

import type { NookApi } from "./api";
import { logout, userName } from "./auth";
import { Buecher } from "./Buecher";
import { Freunde } from "./Freunde";
import { PushToggle } from "./PushToggle";

type Page = "buecher" | "freunde";
const TITLES: Record<Page, string> = { buecher: "Bücher", freunde: "Freunde" };

const pageOf = (hash: string): Page => (hash === "#freunde" ? "freunde" : "buecher");

/** Kopfzeile mit Burger-Menü (Bücher, Freunde mit Zähler offener Anfragen, Abmelden) und die Seite. */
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
    api.friends().then((f) => setRequests(f.incoming.length), () => undefined);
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
            <div className="topbar-title">NOOK</div>
          </header>
          {menu && (
            <>
              <button type="button" className="menu-backdrop" aria-label="Menü schließen" onClick={() => setMenu(false)} />
              <nav className="menu">
                <a className={`side-link${page === "buecher" ? " active" : ""}`} href="#" onClick={() => setMenu(false)}>
                  <i className="bi bi-book" />
                  <span>Bücher</span>
                </a>
                <a className={`side-link${page === "freunde" ? " active" : ""}`} href="#freunde" onClick={() => setMenu(false)}>
                  <i className="bi bi-people-fill" />
                  <span>Freunde</span>
                  <span className="count mono">{requests || ""}</span>
                </a>
                <PushToggle api={api} />
                <button type="button" className="side-link" onClick={logout}>
                  <i className="bi bi-box-arrow-right" />
                  <span>Abmelden · {userName()}</span>
                </button>
              </nav>
            </>
          )}
          <div className="page-head">
            <h1>{TITLES[page]}</h1>
          </div>
          {page === "buecher" ? <Buecher api={api} /> : <Freunde api={api} />}
        </div>
      </main>
    </div>
  );
}
