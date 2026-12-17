/**
 * Login über den eigenen User Pool von Nook: Benutzername oder E-Mail und Passwort direkt an Cognito
 * (USER_PASSWORD_AUTH), kein MFA. Registrieren nur mit Einladungslink (Cognito prüft den Code per Pre-Sign-up).
 * Den Refresh-Token (365 Tage) hält /api/auth im HttpOnly-Cookie, im localStorage liegen nur ID- und Access-Token.
 */

export interface AppConfig {
  region: string;
  userPoolClientId: string;
}

interface Tokens {
  access_token: string;
  id_token: string;
  expires_at: number;
}

interface AuthResult {
  AccessToken: string;
  IdToken: string;
  RefreshToken?: string;
  ExpiresIn: number;
}

/** Fehler, die Cognito bewusst meldet (falsches Passwort, Name vergeben), im Gegensatz zu Netzfehlern. */
export class AuthError extends Error {}

const TOKEN_KEY = "nook.auth";
const AUTH_BASE = "/api/auth";
const AUTH_HEADERS = { "content-type": "application/json", "x-nook-auth": "1" };

// Feste Liste: Tokens und Passwort gehen nur an Cognito
const COGNITO_ENDPOINTS: Record<string, string> = {
  "eu-central-1": "https://cognito-idp.eu-central-1.amazonaws.com/",
};

const MESSAGES: Record<string, string> = {
  NotAuthorizedException: "Name oder Passwort falsch",
  UserNotFoundException: "Name oder Passwort falsch",
  UsernameExistsException: "Den Benutzernamen gibt es schon",
  AliasExistsException: "Mit dieser E-Mail gibt es schon ein Konto",
  UserLambdaValidationException: "Einladungslink ungültig oder Benutzername nicht erlaubt",
  InvalidPasswordException: "Das Passwort braucht mindestens 10 Zeichen, darunter Kleinbuchstaben und Ziffern",
  CodeMismatchException: "Code stimmt nicht",
  ExpiredCodeException: "Code ist abgelaufen",
  TooManyRequestsException: "Zu viele Versuche, bitte kurz warten",
  LimitExceededException: "Zu viele Versuche, bitte später noch mal",
};

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function readTokens(): Tokens | null {
  try {
    const raw = storage()?.getItem(TOKEN_KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  } catch {
    return null;
  }
}

function writeTokens(tokens: Tokens | null): void {
  if (tokens) storage()?.setItem(TOKEN_KEY, JSON.stringify(tokens));
  else storage()?.removeItem(TOKEN_KEY);
}

async function cognito<T>(config: AppConfig, action: string, body: object): Promise<T> {
  const endpoint = COGNITO_ENDPOINTS[config.region];
  if (!endpoint) throw new AuthError(`Unbekannte Region ${config.region}`);
  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "content-type": "application/x-amz-json-1.1", "x-amz-target": `AWSCognitoIdentityProviderService.${action}` },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const type = String(data.__type ?? "").split("#").pop() ?? "";
    throw new AuthError(MESSAGES[type] ?? `Fehlgeschlagen (${res.status}${type ? `, ${type}` : ""})`);
  }
  return data as T;
}

function toTokens(r: AuthResult): Tokens {
  return { access_token: r.AccessToken, id_token: r.IdToken, expires_at: Date.now() + r.ExpiresIn * 1000 };
}

/** Login mit Benutzername oder E-Mail. Der Refresh-Token geht direkt ins Cookie. */
export async function login(config: AppConfig, name: string, password: string): Promise<void> {
  const data = await cognito<{ AuthenticationResult?: AuthResult; ChallengeName?: string }>(config, "InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    ClientId: config.userPoolClientId,
    AuthParameters: { USERNAME: name.trim().toLowerCase(), PASSWORD: password },
  });
  const result = data.AuthenticationResult;
  if (!result) throw new AuthError(`Anmeldung nicht abgeschlossen (${data.ChallengeName ?? "unbekannt"})`);
  const res = await fetch(`${AUTH_BASE}/session`, {
    method: "POST",
    headers: AUTH_HEADERS,
    credentials: "same-origin",
    body: JSON.stringify({ refreshToken: result.RefreshToken }),
  });
  if (res.status !== 204) throw new AuthError(`Anmeldung nicht gespeichert (${res.status})`);
  writeTokens(toTokens(result));
}

/** Konto anlegen mit Einladungscode, danach gleich anmelden. */
export async function register(config: AppConfig, invite: string, name: string, email: string, password: string): Promise<void> {
  const username = name.trim();
  await cognito(config, "SignUp", {
    ClientId: config.userPoolClientId,
    Username: username,
    Password: password,
    UserAttributes: [{ Name: "email", Value: email.trim() }],
    ValidationData: [{ Name: "invite", Value: invite }],
  });
  await login(config, username, password);
}

export async function forgotPassword(config: AppConfig, name: string): Promise<void> {
  await cognito(config, "ForgotPassword", { ClientId: config.userPoolClientId, Username: name.trim().toLowerCase() });
}

export async function resetPassword(config: AppConfig, name: string, code: string, password: string): Promise<void> {
  await cognito(config, "ConfirmForgotPassword", {
    ClientId: config.userPoolClientId,
    Username: name.trim().toLowerCase(),
    ConfirmationCode: code.trim(),
    Password: password,
  });
}

export function logout(): void {
  void fetch(`${AUTH_BASE}/logout`, { method: "POST", headers: AUTH_HEADERS, credentials: "same-origin", keepalive: true }).catch(() => undefined);
  writeTokens(null);
  window.location.reload();
}

export function isLoggedIn(): boolean {
  return readTokens() !== null;
}

let refreshing: Promise<string | null> | null = null;

async function refresh(): Promise<string | null> {
  const res = await fetch(`${AUTH_BASE}/refresh`, { method: "POST", headers: AUTH_HEADERS, credentials: "same-origin" });
  if (res.status === 401) {
    writeTokens(null);
    return null;
  }
  if (!res.ok) throw new TypeError(`Erneuern fehlgeschlagen (${res.status})`);
  const fresh = toTokens((await res.json()) as AuthResult);
  writeTokens(fresh);
  return fresh.id_token;
}

/** Gültiges ID-Token (enthält den Benutzernamen), bei Bedarf erneuert. Gleichzeitige Aufrufe teilen sich eine Erneuerung. */
export async function idToken({ force = false } = {}): Promise<string | null> {
  const tokens = readTokens();
  if (!tokens) return null;
  if (!force && tokens.expires_at - Date.now() > 5 * 60_000) return tokens.id_token;
  refreshing ??= refresh().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

/** Benutzername aus dem ID-Token. */
export function userName(): string | null {
  const token = readTokens()?.id_token;
  if (!token) return null;
  try {
    return JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")))["cognito:username"] ?? null;
  } catch {
    return null;
  }
}
