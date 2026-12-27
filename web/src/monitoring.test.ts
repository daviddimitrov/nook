import { describe, expect, it } from "vitest";

import { probleme, wann } from "./monitoring";
import type { MonitoringStatus } from "./types";

const gut: MonitoringStatus = { users: 7, active: 4, approvals: 0, usd: 4.12, maxUsd: 10, last: null, next: null, failed: [], errors: 0 };

describe("Monitoring", () => {
  it("nennt Tage relativ, UTC ohne Zone", () => {
    const now = new Date("2026-12-27T12:00:00Z");
    expect(wann("2026-12-27T12:00:00", now)).toMatch(/^heute, \d\d:00 Uhr$/);
    expect(wann("2026-12-28T12:00:00", now)).toMatch(/^morgen, /);
    expect(wann("2026-12-26T12:00:00", now)).toMatch(/^gestern, /);
    expect(wann("2026-11-28T12:00:00", now)).toMatch(/^28\.11\., /);
  });
  it("meldet Probleme, auch wenn eine Quelle fehlt", () => {
    expect(probleme(gut)).toEqual([]);
    expect(probleme({ ...gut, usd: 10, errors: null, failed: [{ name: "maxi", at: "", error: "x" }] })).toHaveLength(3);
    expect(probleme({ ...gut, errors: 2 })).toEqual(["2 Serverfehler in den letzten 24 Stunden."]);
  });
});
