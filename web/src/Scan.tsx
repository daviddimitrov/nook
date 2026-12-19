import { useEffect, useRef, useState } from "react";
import { errorText, type NookApi } from "./api";
import type { BookHit } from "./types";

type Mode = "barcode" | "cover";

/** Vollbild-Kamera: Strichcode (ISBN) oder Cover-Foto. Treffer gehen an onHit, die Kamera bleibt offen (mehrere Bücher hintereinander). */
export function Scanner({ api, paused, onHit, onClose, onTitle }: { api: NookApi; paused: boolean; onHit: (h: BookHit) => void; onClose: () => void; onTitle: () => void }) {
  const [mode, setMode] = useState<Mode>("barcode");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const last = useRef({ code: "", at: 0 });
  const live = useRef({ paused, onHit });
  live.current = { paused, onHit };

  const lookup = (code: string) => {
    const now = Date.now();
    if (live.current.paused || (code === last.current.code && now - last.current.at < 4000)) return;
    last.current = { code, at: now };
    setBusy(true);
    api
      .bookByIsbn(code)
      .then((r) => (r[0] ? (setMsg(""), live.current.onHit(r[0])) : setMsg("Nicht gefunden")))
      .catch((e: unknown) => setMsg(errorText(e, "Suche nicht erreichbar")))
      .finally(() => setBusy(false));
  };

  useEffect(() => {
    let stream: MediaStream | undefined;
    let stop = () => {};
    let gone = false;
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: "environment" }, audio: false })
      .then(async (s) => {
        if (gone) return s.getTracks().forEach((t) => t.stop());
        stream = s;
        const v = video.current;
        if (!v) return;
        v.srcObject = s;
        await v.play();
        if (mode !== "barcode") return;
        const isbn = (text: string) => /^97[89]\d{10}$/.test(text) && lookup(text);
        if ("BarcodeDetector" in window) {
          const det = new (window as unknown as { BarcodeDetector: new (o: object) => { detect: (v: HTMLVideoElement) => Promise<{ rawValue: string }[]> } }).BarcodeDetector({ formats: ["ean_13"] });
          const timer = setInterval(() => det.detect(v).then((r) => r[0] && isbn(r[0].rawValue)).catch(() => {}), 300);
          stop = () => clearInterval(timer);
        } else {
          // Safari kennt kein BarcodeDetector: zxing erst bei Bedarf laden
          const { BrowserMultiFormatReader } = await import("@zxing/browser");
          const { BarcodeFormat, DecodeHintType } = await import("@zxing/library");
          const reader = new BrowserMultiFormatReader(new Map([[DecodeHintType.POSSIBLE_FORMATS, [BarcodeFormat.EAN_13]]]), { delayBetweenScanAttempts: 250 });
          const ctl = await reader.decodeFromVideoElement(v, (r) => r && isbn(r.getText()));
          stop = () => ctl.stop();
        }
      })
      .catch(() => setMsg("Kein Kamerazugriff. Erlaube die Kamera in den Einstellungen."));
    return () => {
      gone = true;
      stop();
      stream?.getTracks().forEach((t) => t.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  // Foto auf 1024 px verkleinern (Kosten, Upload), dann liest Haiku Titel und Autor
  const shoot = () => {
    const v = video.current;
    if (!v || !v.videoWidth || busy) return;
    const k = Math.min(1, 1024 / Math.max(v.videoWidth, v.videoHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(v.videoWidth * k);
    c.height = Math.round(v.videoHeight * k);
    c.getContext("2d")?.drawImage(v, 0, 0, c.width, c.height);
    setBusy(true);
    api
      .scanCover(c.toDataURL("image/jpeg", 0.8).split(",")[1])
      .then((r) => (r[0] ? (setMsg(""), onHit(r[0])) : setMsg("Nicht gefunden")))
      .catch((e: unknown) => setMsg(errorText(e, "Erkennung nicht erreichbar")))
      .finally(() => setBusy(false));
  };

  return (
    <div className="scan" role="dialog" aria-label="Buch scannen">
      <video ref={video} playsInline muted />
      <div className="scan-top">
        <div className="scan-tabs">
          <button type="button" className={mode === "barcode" ? "on" : ""} onClick={() => { setMsg(""); setMode("barcode"); }}>Barcode</button>
          <button type="button" className={mode === "cover" ? "on" : ""} onClick={() => { setMsg(""); setMode("cover"); }}>Cover</button>
        </div>
        <button type="button" className="icon-btn" aria-label="Schließen" onClick={onClose}><i className="bi bi-x-lg" /></button>
      </div>
      {mode === "barcode" && <div className="scan-frame"><i /></div>}
      <div className="scan-bottom">
        <div className="scan-hint">{busy ? "Suche läuft …" : mode === "barcode" ? "Halte den Strichcode in den Rahmen" : "Halte das Cover ins Bild"}</div>
        {msg && (
          <div className="scan-msg">
            {msg}
            {msg === "Nicht gefunden" && <button type="button" className="chip-btn" onClick={onTitle}>Per Titel suchen</button>}
          </div>
        )}
        {mode === "cover" && <button type="button" className="scan-shutter" aria-label="Foto aufnehmen" disabled={busy} onClick={shoot} />}
      </div>
    </div>
  );
}
