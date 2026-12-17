import { afterEach, describe, expect, it, vi } from "vitest";
import { currentSubscription, pushState, pushStatusText, urlB64ToUint8Array } from "./push";

describe("push", () => {
  it("wandelt base64url in Bytes", () => {
    expect(Array.from(urlB64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlB64ToUint8Array("-_8"))).toEqual([251, 255]);
  });

  it("hat zu jedem Zustand einen Text", () => {
    for (const s of ["unsupported", "denied", "on", "off"] as const) expect(pushStatusText(s).length).toBeGreaterThan(5);
    expect(pushStatusText("on")).toContain("An");
  });
});

describe("pushState", () => {
  afterEach(() => vi.unstubAllGlobals());

  function stub(permission: string, sub: unknown, supported = true) {
    const nav = supported ? { serviceWorker: { getRegistration: async () => ({ pushManager: { getSubscription: async () => sub } }) } } : {};
    vi.stubGlobal("navigator", nav);
    vi.stubGlobal("window", supported ? { PushManager: {}, Notification: {} } : {});
    vi.stubGlobal("Notification", { permission });
  }

  it("erkennt die vier Zustände", async () => {
    stub("default", null, false);
    expect(await pushState()).toBe("unsupported");
    stub("denied", null);
    expect(await pushState()).toBe("denied");
    stub("granted", null);
    expect(await pushState()).toBe("off");
    stub("granted", { endpoint: "https://x" });
    expect(await pushState()).toBe("on");
    vi.stubGlobal("navigator", { serviceWorker: { getRegistration: async () => undefined } });
    expect(await currentSubscription()).toBeNull();
  });
});
