/** Mitteilungen auf diesem Gerät. Der Service Worker (`public/sw.js`) zeigt sie an, auch wenn die App zu ist. */

export type PushState = "unsupported" | "denied" | "on" | "off";

export function urlB64ToUint8Array(text: string): Uint8Array<ArrayBuffer> {
  const raw = atob((text + "=".repeat((4 - (text.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

export function pushSupported(): boolean {
  return typeof navigator !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

export async function currentSubscription(): Promise<PushSubscription | null> {
  const reg = await navigator.serviceWorker.getRegistration("/");
  return reg ? reg.pushManager.getSubscription() : null;
}

/** Status dieses Geräts: nicht möglich, blockiert, an oder aus. */
export async function pushState(): Promise<PushState> {
  if (!pushSupported()) return "unsupported";
  if (Notification.permission === "denied") return "denied";
  return (await currentSubscription()) ? "on" : "off";
}

export function pushStatusText(state: PushState): string {
  switch (state) {
    case "unsupported":
      return "Auf dem iPhone nur in der App vom Homescreen.";
    case "denied":
      return "Blockiert. In den Einstellungen wieder erlauben.";
    case "on":
      return "An auf diesem Gerät.";
    default:
      return "Aus auf diesem Gerät.";
  }
}
