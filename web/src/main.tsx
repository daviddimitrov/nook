import { StrictMode } from "react";
import { createRoot } from "react-dom/client";


import { NookApi } from "./api";
import { App } from "./App";
import { idToken, isLoggedIn, type AppConfig } from "./auth";
import { Login } from "./Login";
import "./styles.css";
import "./neon.css";
import "./todo.css";
import "./buecher.css";
import "./kino.css";
import "./nook.css";

/** Ohne Netz lässt sich ein abgelaufenes Token nicht erneuern. Wer angemeldet ist, kommt trotzdem rein. */
async function signedIn(): Promise<boolean> {
  try {
    return (await idToken()) !== null;
  } catch {
    return isLoggedIn();
  }
}

/**
 * iOS 26 (WebKit-Bug 297779): nach dem Schließen der Tastatur bleibt die feste Tab-Leiste mitten im Bild hängen.
 * Ein Mini-Scroll (1 px hin und zurück) lässt Safari die Ansicht neu ausrichten.
 * shortcut: Umgehung für einen Apple-Fehler, entfernen sobald iOS ihn behebt.
 */
function fixViewportAfterKeyboard() {
  const typing = () => document.activeElement?.matches("input, textarea, select, [contenteditable]");
  const realign = () => {
    if (typing()) return;
    const y = window.scrollY;
    window.scrollTo(0, y + 1);
    window.scrollTo(0, y);
  };
  // Die Tastatur fährt ca. 300 ms lang ein/aus; ein einzelner Scroll nach 100 ms kommt zu früh und greift nicht.
  const later = () => [100, 400, 800].forEach((ms) => setTimeout(realign, ms));
  document.addEventListener("focusout", later);
  // Der Streifen unten tritt nur auf, wenn die Seite scrollbar ist: genau dann wirkt der Mini-Scroll. Daher auch beim Öffnen/Zurückkehren.
  window.addEventListener("pageshow", later);
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && later());
  later();
  window.visualViewport?.addEventListener("resize", later);
  // Bleibt die Ansicht verschoben (offsetTop > 0) obwohl keine Tastatur offen ist, springt die feste Tab-Leiste mit.
  window.visualViewport?.addEventListener("scroll", () => {
    if (!typing() && (window.visualViewport?.offsetTop ?? 0) > 0 && window.scrollY === 0) later();
  });
}

async function start() {
  fixViewportAfterKeyboard();
  if (import.meta.env.PROD && "serviceWorker" in navigator) void navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  document.documentElement.dataset.area = "freizeit";
  const root = createRoot(document.getElementById("root") as HTMLElement);
  try {
    const config = (await (await fetch("/config.json", { cache: "no-store" })).json()) as AppConfig;
    const invite = new URLSearchParams(window.location.search).get("einladung");
    if (invite || !(await signedIn())) {
      root.render(
        <StrictMode>
          <Login config={config} invite={invite} onDone={() => window.location.replace("/")} />
        </StrictMode>,
      );
      return;
    }
    root.render(
      <StrictMode>
        <App api={new NookApi()} />
      </StrictMode>,
    );
  } catch (err) {
    root.render(<p className="error" style={{ padding: 24 }}>Start fehlgeschlagen: {String(err)}</p>);
  }
}

void start();
