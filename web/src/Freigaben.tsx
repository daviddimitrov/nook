import { useEffect, useState } from "react";

import { errorText, type NookApi } from "./api";
import { logout, userName } from "./auth";
import { ask, notify } from "./meldungen";

type Approval = Awaited<ReturnType<NookApi["approvals"]>>[number];

/** Neues Konto vor der Freigabe: nur diese Seite. Freigegeben geht es beim nächsten Öffnen los. */
export function Warten({ onCheck }: { onCheck: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="login warten">
      <div className="brand-title">PURL</div>
      <i className="bi bi-hourglass-split warten-icon" />
      <h1>Fast da{userName() ? `, ${userName()?.toUpperCase()}` : ""}!</h1>
      <p className="muted center">Dein Konto wartet auf Freigabe. Sobald es freigegeben ist, geht es beim nächsten Öffnen los.</p>
      <div className="login-form">
        <button type="button" className="btn primary" disabled={busy} onClick={() => (setBusy(true), void onCheck().finally(() => setBusy(false)))}>
          Nochmal prüfen
        </button>
        <button type="button" className="btn" onClick={logout}>Abmelden</button>
      </div>
    </div>
  );
}

const ago = (at: string) => {
  const min = Math.max(0, Math.round((Date.now() - new Date(at).getTime()) / 60000));
  return min < 60 ? `vor ${min} Min` : min < 1440 ? `vor ${Math.round(min / 60)} Std` : `vor ${Math.round(min / 1440)} Tagen`;
};

/** Nur für den Admin: neue Konten freigeben oder ablehnen (Ablehnen löscht das Konto ohne Nachricht). */
export function Freigaben({ api, onChange }: { api: NookApi; onChange: () => void }) {
  const [list, setList] = useState<Approval[] | null>(null);
  const load = () => api.approvals().then(setList, (e) => notify(errorText(e, "Hat nicht geklappt"), "e"));
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);
  const act = (run: Promise<unknown>, text: string) =>
    run.then(
      () => (notify(text, "p"), void load(), onChange()),
      (e) => notify(errorText(e, "Hat nicht geklappt"), "e"),
    );
  const no = async (a: Approval) => {
    if (await ask({ title: `${a.name.toUpperCase()} ablehnen?`, text: "Das Konto wird gelöscht. Die Person erfährt nichts.", ok: "Ablehnen" })) void act(api.reject(a.id), "Abgelehnt");
  };
  if (list?.length === 0) return <div className="empty">Niemand wartet gerade.</div>;
  return (
    <section className="freigaben">
      {list?.map((a) => (
        <div key={a.id} className="freigabe">
          <b>{a.name.toUpperCase()}</b>
          <small className="muted">
            eingeladen von {a.by.toUpperCase()} · {ago(a.at)}
          </small>
          <div className="freigabe-acts">
            <button type="button" className="btn primary" onClick={() => void act(api.approve(a.id), `${a.name.toUpperCase()} ist drin`)}>
              Freigeben
            </button>
            <button type="button" className="btn" onClick={() => void no(a)}>
              Ablehnen
            </button>
          </div>
        </div>
      ))}
    </section>
  );
}
