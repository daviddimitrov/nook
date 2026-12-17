import { useEffect, useState, type FormEvent } from "react";

import { forgotPassword, login, register, resetPassword, type AppConfig } from "./auth";

type Mode = "login" | "register" | "forgot" | "reset";

/** Anmelden, Registrieren (nur mit Einladungslink ?einladung=…) und Passwort vergessen. */
export function Login({ config, invite, onDone }: { config: AppConfig; invite: string | null; onDone: () => void }) {
  const [mode, setMode] = useState<Mode>(invite ? "register" : "login");
  const [inviter, setInviter] = useState<string | null | false>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!invite) return;
    fetch(`/api/invite/${encodeURIComponent(invite)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { name: string } | null) => setInviter(d?.name ?? false), () => setInviter(false));
  }, [invite]);

  const run = (fn: () => Promise<void>) => async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const nameOk = /^[A-Za-z0-9._]{3,20}$/.test(name.trim());

  return (
    <div className="login">
      <img className="login-logo" src="/icon-192.png" alt="" width="96" height="96" />
      <div className="brand-title">NOOK</div>

      {mode === "login" && (
        <form className="login-form" onSubmit={run(async () => {
            await login(config, name, password);
            onDone();
          })}>
          <label className="field">
            <span>Benutzername oder E-Mail</span>
            <input autoComplete="username" autoCapitalize="none" value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label className="field">
            <span>Passwort</span>
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          <button className="btn primary" disabled={busy}>Anmelden</button>
          <button type="button" className="link-muted" onClick={() => setMode("forgot")}>Passwort vergessen?</button>
          <p className="muted small center">Neu hier? Nur mit Einladungslink.</p>
        </form>
      )}

      {mode === "register" && (
        <form className="login-form" onSubmit={run(async () => {
            await register(config, invite ?? "", name, email, password);
            window.history.replaceState(null, "", "/");
            onDone();
          })}>
          <p className="muted center">
            {inviter === null ? "Einladung wird geprüft …" : inviter === false ? "Dieser Einladungslink gilt nicht (mehr)." : inviter === "Nook" ? "Willkommen bei Nook" : `${inviter} hat dich eingeladen`}
          </p>
          {inviter !== false && (
            <>
              <label className="field">
                <span>E-Mail</span>
                <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </label>
              <label className="field">
                <span>Benutzername</span>
                <input autoComplete="username" autoCapitalize="none" value={name} onChange={(e) => setName(e.target.value)} required />
                <small className={name && !nameOk ? "error-text" : "muted"}>3–20 Zeichen: Buchstaben, Ziffern, Punkt, Unterstrich. Später nicht änderbar.</small>
              </label>
              <label className="field">
                <span>Passwort</span>
                <input type="password" autoComplete="new-password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} required />
                <small className="muted">Mindestens 10 Zeichen mit Kleinbuchstaben und Ziffern.</small>
              </label>
              <button className="btn primary" disabled={busy || !nameOk || !inviter}>Konto anlegen</button>
            </>
          )}
          <button type="button" className="link-muted" onClick={() => setMode("login")}>Ich habe schon ein Konto</button>
        </form>
      )}

      {mode === "forgot" && (
        <form className="login-form" onSubmit={run(async () => {
            await forgotPassword(config, name);
            setMode("reset");
          })}>
          <label className="field">
            <span>Benutzername oder E-Mail</span>
            <input autoCapitalize="none" value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <button className="btn primary" disabled={busy}>Code per Mail schicken</button>
          <button type="button" className="link-muted" onClick={() => setMode("login")}>Zurück</button>
        </form>
      )}

      {mode === "reset" && (
        <form className="login-form" onSubmit={run(async () => {
            await resetPassword(config, name, code, password);
            await login(config, name, password);
            onDone();
          })}>
          <p className="muted center">Code aus der Mail und neues Passwort eingeben.</p>
          <label className="field">
            <span>Code</span>
            <input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required />
          </label>
          <label className="field">
            <span>Neues Passwort</span>
            <input type="password" autoComplete="new-password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          <button className="btn primary" disabled={busy}>Passwort setzen</button>
        </form>
      )}

      {error && <p className="error-text center">{error}</p>}
    </div>
  );
}
