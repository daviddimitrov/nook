import { useEffect, useRef, useState } from "react";
import { errorText, type NookApi } from "./api";
import { fire, REGAL_CHANGED, REGAL_OPEN } from "./poll";
import { padRect, renderCrop } from "./regal";
import type { BookHit } from "./types";

type Mode = "barcode" | "cover" | "regal";

/** Vollbild-Kamera: Strichcode (ISBN) oder Cover-Foto. Treffer gehen an onHit, die Kamera bleibt offen (mehrere Bücher hintereinander). */
export function Scanner({ api, paused, onHit, onClose, onTitle }: { api: NookApi; paused: boolean; onHit: (h: BookHit) => void; onClose: () => void; onTitle: () => void }) {
  const [mode, setMode] = useState<Mode>("barcode");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [shots, setShots] = useState({ photos: 0, books: 0 });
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
      ?.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 } }, audio: false })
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

  // Regal: Raster aufs Foto, Rechtecke finden, jeden Ausschnitt einzeln lesen und drehen lassen,
  // Rechteck nachziehen, aufrecht drehen, im Stapel speichern. Ausschnitte ohne Buch fallen weg.
  const readShelf = async (shelf: HTMLCanvasElement) => {
    const grid = document.createElement("canvas");
    grid.width = shelf.width;
    grid.height = shelf.height;
    const g = grid.getContext("2d");
    if (!g) return 0;
    g.drawImage(shelf, 0, 0);
    g.font = `bold ${Math.round(grid.width / 40)}px sans-serif`;
    g.lineWidth = 2;
    for (let p = 10; p < 100; p += 10) {
      const x = (p / 100) * grid.width;
      const y = (p / 100) * grid.height;
      g.strokeStyle = "rgba(255,255,255,.55)";
      g.beginPath();
      g.moveTo(x, 0);
      g.lineTo(x, grid.height);
      g.moveTo(0, y);
      g.lineTo(grid.width, y);
      g.stroke();
      g.fillStyle = "#ff0";
      g.fillText(String(p), x + 4, grid.width / 40);
      g.fillText(String(p), 4, y - 4);
    }
    const boxes = await api.regalFoto(grid.toDataURL("image/jpeg", 0.85).split(",")[1]);
    const rects = boxes.map((b) => padRect(b, shelf.width, shelf.height, 0.25));
    setMsg(`${rects.length} Bücher gefunden, lese die Rücken …`);
    const url = (c: HTMLCanvasElement) => c.toDataURL("image/jpeg", 0.8);
    const loose = rects.map((r) => renderCrop(shelf, r, 0, 640));
    const groups = Array.from({ length: Math.ceil(loose.length / 8) }, (_, i) => loose.slice(i * 8, i * 8 + 8));
    const reads = (await Promise.all(groups.map((c) => api.regalLesen(c.map((x) => url(x).split(",")[1]))))).flat();
    const items = rects.flatMap((r, i) => {
      const read = reads[i];
      if (!read || !read.book) return [];
      // Enges Rechteck aus dem Ausschnitt aufs Foto zurückrechnen, sonst der lockere Ausschnitt
      const t = read.box && padRect(read.box, r.sw, r.sh, 0.05);
      const rect = t ? { sx: r.sx + t.sx, sy: r.sy + t.sy, sw: t.sw, sh: t.sh } : r;
      return [{ title: read.title, author: read.author, hit: read.hit, crop: url(renderCrop(shelf, rect, read.turn)) }];
    });
    if (items.length) await api.regalAdd(items);
    fire(REGAL_CHANGED);
    return items.length;
  };

  // Cover: auf 1024 px verkleinern (Kosten, Upload). Regal: 2000 px, sonst sind die Rücken nicht lesbar.
  const shoot = () => {
    const v = video.current;
    if (!v || !v.videoWidth || busy) return;
    const regal = mode === "regal";
    const k = Math.min(1, (regal ? 2000 : 1024) / Math.max(v.videoWidth, v.videoHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(v.videoWidth * k);
    c.height = Math.round(v.videoHeight * k);
    c.getContext("2d")?.drawImage(v, 0, 0, c.width, c.height);
    const image = c.toDataURL("image/jpeg", 0.85).split(",")[1];
    setBusy(true);
    if (regal) {
      void readShelf(c)
        .then((n) => {
          setMsg(n ? "" : "Keine Bücher erkannt. Näher ran oder mehr Licht.");
          if (n) setShots((s) => ({ photos: s.photos + 1, books: s.books + n }));
        })
        .catch((e: unknown) => setMsg(errorText(e, "Erkennung nicht erreichbar")))
        .finally(() => setBusy(false));
      return;
    }
    api
      .scanCover(image)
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
          <button type="button" className={mode === "regal" ? "on" : ""} onClick={() => { setMsg(""); setMode("regal"); }}>Regal</button>
        </div>
        <button type="button" className="icon-btn" aria-label="Schließen" onClick={onClose}><i className="bi bi-x-lg" /></button>
      </div>
      {mode === "barcode" && <div className="scan-frame"><i /></div>}
      <div className="scan-bottom">
        <div className="scan-hint">{busy ? "Suche läuft …" : mode === "barcode" ? "Halte den Strichcode in den Rahmen" : mode === "cover" ? "Halte das Cover ins Bild" : "Ein Regalbrett pro Foto, 8 bis 15 Bücher. Rücken gerade und scharf."}</div>
        {msg && (
          <div className="scan-msg">
            {msg}
            {msg === "Nicht gefunden" && <button type="button" className="chip-btn" onClick={onTitle}>Per Titel suchen</button>}
          </div>
        )}
        {mode === "regal" && shots.photos > 0 && (
          <button type="button" className="chip-btn big" onClick={() => { onClose(); fire(REGAL_OPEN); }}>
            Fertig, {shots.books} Bücher prüfen
          </button>
        )}
        {mode !== "barcode" && <button type="button" className="scan-shutter" aria-label="Foto aufnehmen" disabled={busy} onClick={shoot} />}
      </div>
    </div>
  );
}
