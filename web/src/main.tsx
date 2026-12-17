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

async function start() {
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
