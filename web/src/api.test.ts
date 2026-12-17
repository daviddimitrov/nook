import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, NookApi, OfflineError, cache, errorText } from "./api";

vi.mock("./auth", () => ({ idToken: vi.fn(async () => "tok"), logout: vi.fn() }));

function respond(status: number, body?: unknown) {
  return vi.fn(async () => new Response(body === undefined ? "" : JSON.stringify(body), { status }));
}

class MemoryStorage {
  data = new Map<string, string>();
  getItem = (k: string) => this.data.get(k) ?? null;
  setItem = (k: string, v: string) => void this.data.set(k, v);
  removeItem = (k: string) => void this.data.delete(k);
}

beforeEach(() => vi.stubGlobal("window", { localStorage: new MemoryStorage(), location: { reload: vi.fn() } }));
afterEach(() => vi.unstubAllGlobals());

describe("NookApi", () => {
  it("schickt das Token und liest JSON", async () => {
    const fetch = respond(200, [{ id: "a" }]);
    vi.stubGlobal("fetch", fetch);
    expect(await new NookApi().books()).toEqual([{ id: "a" }]);
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/books");
    expect((init.headers as Record<string, string>).authorization).toBe("Bearer tok");
  });
  it("kodiert IDs und Parameter", async () => {
    const fetch = respond(200);
    vi.stubGlobal("fetch", fetch);
    const api = new NookApi();
    await api.deleteBook("a/b");
    await api.findUser("Moon Boy");
    await api.share("x", "lese", ["u2"]);
    const urls = fetch.mock.calls.map((c) => (c as unknown as [string])[0]);
    expect(urls).toEqual(["/api/books/a%2Fb", "/api/users?name=Moon%20Boy", "/api/shares"]);
  });
  it("meldet Serverfehler mit Text und ohne Netz als Offline", async () => {
    vi.stubGlobal("fetch", respond(400, { message: "Nur an Freunde" }));
    const err = await new NookApi().sendRequest("u2").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(errorText(err, "x")).toBe("Nur an Freunde");
    expect(errorText(new Error("y"), "x")).toBe("x");
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("offline"))));
    await expect(new NookApi().friends()).rejects.toBeInstanceOf(OfflineError);
  });
  it("versucht 401 einmal mit frischem Token", async () => {
    const fetch = vi.fn().mockResolvedValueOnce(new Response("", { status: 401 })).mockResolvedValueOnce(new Response(JSON.stringify({ name: "m" }), { status: 200 }));
    vi.stubGlobal("fetch", fetch);
    expect(await new NookApi().me()).toEqual({ name: "m" });
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it("merkt sich den letzten Stand", () => {
    cache.set("x", [1]);
    expect(cache.get("x")).toEqual([1]);
    expect(cache.get("fehlt")).toBeNull();
  });
});
