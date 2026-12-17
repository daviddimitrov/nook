import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthError, forgotPassword, idToken, isLoggedIn, login, register, resetPassword, userName } from "./auth";

const config = { region: "eu-central-1", userPoolClientId: "client" };
const jwt = (claims: object) => `x.${btoa(JSON.stringify(claims))}.y`;
const result = { AccessToken: "a", IdToken: jwt({ "cognito:username": "MoonBoy" }), RefreshToken: "r", ExpiresIn: 3600 };

function json(status: number, body: unknown = {}) {
  return new Response(JSON.stringify(body), { status });
}

class MemoryStorage {
  data = new Map<string, string>();
  getItem = (k: string) => this.data.get(k) ?? null;
  setItem = (k: string, v: string) => void this.data.set(k, v);
  removeItem = (k: string) => void this.data.delete(k);
}

beforeEach(() => vi.stubGlobal("window", { localStorage: new MemoryStorage(), location: { reload: vi.fn() } }));
afterEach(() => vi.unstubAllGlobals());

describe("auth", () => {
  it("meldet an und gibt den Refresh-Token ans Cookie", async () => {
    const fetch = vi.fn().mockResolvedValueOnce(json(200, { AuthenticationResult: result })).mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    await login(config, " MoonBoy ", "pw");
    const cognito = JSON.parse((fetch.mock.calls[0][1] as RequestInit).body as string);
    expect(cognito.AuthParameters.USERNAME).toBe("moonboy");
    expect(JSON.parse((fetch.mock.calls[1][1] as RequestInit).body as string)).toEqual({ refreshToken: "r" });
    expect(isLoggedIn()).toBe(true);
    expect(userName()).toBe("MoonBoy");
    expect(await idToken()).toBe(result.IdToken);
  });
  it("übersetzt Cognito-Fehler", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(400, { __type: "x#UserLambdaValidationException" })));
    await expect(register(config, "code", "MoonBoy", "m@x.de", "passwort12")).rejects.toThrow("Einladungslink ungültig");
    vi.stubGlobal("fetch", vi.fn(async () => json(400, { __type: "Seltsam" })));
    await expect(forgotPassword(config, "m")).rejects.toBeInstanceOf(AuthError);
  });
  it("registriert mit Einladung und Namen wie gewählt", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json(200, {}))
      .mockResolvedValueOnce(json(200, { AuthenticationResult: result }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    await register(config, "code", "MoonBoy", "m@x.de", "passwort12");
    const signUp = JSON.parse((fetch.mock.calls[0][1] as RequestInit).body as string);
    expect(signUp.Username).toBe("MoonBoy");
    expect(signUp.ValidationData).toEqual([{ Name: "invite", Value: "code" }]);
  });
  it("setzt das Passwort per Code zurück", async () => {
    const fetch = vi.fn(async () => json(200, {}));
    vi.stubGlobal("fetch", fetch);
    await resetPassword(config, "MoonBoy", " 123 ", "neu1234567");
    expect(JSON.parse((fetch.mock.calls[0] as unknown as [string, RequestInit])[1].body as string).ConfirmationCode).toBe("123");
  });
  it("erneuert abgelaufene Tokens über das Cookie, 401 meldet ab", async () => {
    window.localStorage.setItem("nook.auth", JSON.stringify({ access_token: "a", id_token: "alt", expires_at: 0 }));
    vi.stubGlobal("fetch", vi.fn(async () => json(200, { ...result, IdToken: "neu" })));
    expect(await idToken()).toBe("neu");
    window.localStorage.setItem("nook.auth", JSON.stringify({ access_token: "a", id_token: "alt", expires_at: 0 }));
    vi.stubGlobal("fetch", vi.fn(async () => json(401)));
    expect(await idToken()).toBeNull();
    expect(isLoggedIn()).toBe(false);
    expect(userName()).toBeNull();
  });
});
