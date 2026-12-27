import { useEffect, useState, type ReactNode } from "react";

import { errorText, type NookApi } from "./api";
import { probleme, wann } from "./monitoring";
import type { MonitoringStatus } from "./types";

/** Zeile mit Symbol, Titel, Unterzeile und Wert rechts. ok: grüner Haken oder oranges Warndreieck statt Symbol. */
export function Zeile({ icon, ok, title, text, value }: { icon?: string; ok?: boolean; title: string; text?: string; value?: ReactNode }) {
  const symbol = ok === undefined ? icon : ok ? "check-circle-fill ok" : "exclamation-triangle-fill bad";
  return (
    <div className="monitor-row">
      <i className={`bi bi-${symbol}`} aria-hidden="true" />
      <span className="monitor-text">
        <b>{title}</b>
        {text && <small>{text}</small>}
      </span>
      <span className="monitor-value">{value}</span>
    </div>
  );
}

const dollar = (n: number, digits = 2) => `${n.toLocaleString("de-DE", { minimumFractionDigits: digits, maximumFractionDigits: digits })} $`;

/** Nur für den Admin: läuft alles, was kostet es, wer ist dabei. */
export function Monitoring({ api }: { api: NookApi }) {
  const [s, setS] = useState<MonitoringStatus | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.monitoring().then(setS, (e) => setError(errorText(e, "Monitoring nicht erreichbar")));
  }, [api]);
  if (error) return <div className="empty">{error}</div>;
  if (!s) return null;
  const bad = probleme(s);
  const month = new Date().toLocaleDateString("de-DE", { month: "long" });
  return (
    <section className="monitor">
      <div className={`monitor-card monitor-state${bad.length ? " warn" : ""}`} role="status">
        <i className={`bi ${bad.length ? "bi-exclamation-triangle-fill bad" : "bi-check-circle-fill ok"}`} aria-hidden="true" />
        <div>
          <b>{bad.length ? `${bad.length} Problem${bad.length > 1 ? "e" : ""}` : "Alles läuft"}</b>
          <small>{bad.length ? bad.join(" ") : "Geprüft: Läufe, Kosten, Server"}</small>
        </div>
      </div>
      <div className="monitor-card">
        {s.failed.map((f) => (
          <Zeile key={f.name} ok={false} title={`Lauf für ${f.name.toUpperCase()}`} text={`${wann(f.at)}: ${f.error}`} value="Fehler" />
        ))}
        {s.last ? (
          <Zeile ok title={`Letzter Lauf: ${s.last.name.toUpperCase()}`} text={wann(s.last.at)} value={`${s.last.count} Bücher`} />
        ) : (
          <Zeile icon="stars" title="Letzter Lauf" text="Noch keiner" />
        )}
        <Zeile ok={s.usd < s.maxUsd} title={`Bedrock im ${month}`} text={`von ${dollar(s.maxUsd, 0)} Deckel`} value={dollar(s.usd)} />
        <Zeile ok={s.errors === 0} title="Serverfehler" text="Letzte 24 Stunden" value={s.errors ?? "?"} />
      </div>
      <div className="monitor-card">
        <Zeile icon="people-fill" title="Nutzer" text={`${s.active} aktiv in den letzten 7 Tagen`} value={s.users} />
        <Zeile icon="person-check" title="Warten auf Freigabe" value={s.approvals} />
        {s.next && <Zeile icon="clock" title={`Nächster Lauf: ${s.next.name.toUpperCase()}`} text={wann(s.next.at)} />}
      </div>
    </section>
  );
}
