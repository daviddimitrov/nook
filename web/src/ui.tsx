import { useEffect, useState, type RefObject } from "react";

import { renderImage, shareImage } from "./snapshot";

/**
 * Teilen-Knopf: rendert den Bereich vorab als Bild und öffnet beim Tippen das Teilen-Menü (Telegram usw.).
 * version ändert sich, wenn sich der Inhalt ändert; dann wird neu gerendert.
 */
export function ShareImageButton({
  target,
  filename,
  version,
}: {
  target: RefObject<HTMLElement | null>;
  filename: string;
  version: string;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [state, setState] = useState<
    "idle" | "shared" | "copied" | "downloaded" | "error"
  >("idle");

  useEffect(() => {
    setFile(null);
    const timer = setTimeout(() => {
      if (target.current)
        renderImage(target.current, filename).then(setFile, () =>
          setState("error"),
        );
    }, 300);
    return () => clearTimeout(timer);
  }, [target, filename, version]);

  const label =
    file === null
      ? "Bild wird erstellt …"
      : {
          idle: "Teilen",
          shared: "Geteilt",
          copied: "Kopiert",
          downloaded: "Gespeichert",
          error: "Fehlgeschlagen",
        }[state];
  return (
    <button
      type="button"
      className="btn share"
      disabled={file === null}
      onClick={() => {
        if (!file) return;
        // Direkt im Klick, ohne vorheriges await: sonst blockiert Safari das Teilen-Menü.
        shareImage(file)
          .then((result) => setState(result === "cancelled" ? "idle" : result))
          .catch(() => setState("error"))
          .finally(() => setTimeout(() => setState("idle"), 2500));
      }}
    >
      <i className="bi bi-box-arrow-up" /> {label}
    </button>
  );
}
