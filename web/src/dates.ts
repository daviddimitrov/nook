export function fmtDate(iso: string, withYear = false, now: number = Date.now()): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" };
  if (withYear || y !== new Date(now).getFullYear()) opts.year = "numeric";
  return new Date(y, m - 1, d).toLocaleDateString("de-DE", opts);
}
