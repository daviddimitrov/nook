import { useEffect, useState } from "react";

import type { NookApi } from "./api";
import { currentSubscription, pushState, pushStatusText, urlB64ToUint8Array, type PushState } from "./push";

/** Mitteilungen auf diesem Gerät an oder aus. Beim Einschalten kommt gleich eine Testmitteilung. */
export function PushToggle({ api }: { api: NookApi }) {
  const [state, setState] = useState<PushState>("off");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    void pushState().then(setState);
  }, []);

  async function toggle() {
    if (busy || state === "unsupported" || state === "denied") return;
    setBusy(true);
    try {
      if (state === "on") {
        const sub = await currentSubscription();
        if (sub) {
          await api.pushDrop(sub.endpoint);
          await sub.unsubscribe();
        }
      } else if ((await Notification.requestPermission()) === "granted") {
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlB64ToUint8Array(await api.pushKey()) });
        await api.pushSave(sub.toJSON());
        await api.pushTest();
      }
    } catch {
      /* Netz weg oder abgelehnt: der Status unten zeigt, was gilt */
    }
    setState(await pushState());
    setBusy(false);
  }

  return (
    <button type="button" className={`btn settings-btn push-btn${state === "on" ? " on" : ""}`} onClick={toggle} disabled={busy} aria-pressed={state === "on"}>
      <i className={`bi ${state === "on" ? "bi-bell-fill" : "bi-bell"}`} />
      <span>Auf diesem Gerät</span>
      <small>{pushStatusText(state)}</small>
    </button>
  );
}
