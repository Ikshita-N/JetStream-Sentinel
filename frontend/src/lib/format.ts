export const usd = (v: number | null | undefined, digits = 4): string =>
  v === null || v === undefined ? "—" : new Intl.NumberFormat("en-GB", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);

export const pct = (v: number | null | undefined, digits = 1): string =>
  v === null || v === undefined ? "—" : `${v.toFixed(digits)}%`;

export const num = (v: number | null | undefined): string =>
  v === null || v === undefined ? "—" : new Intl.NumberFormat("en-GB").format(v);

export const score = (v: number | null | undefined): string =>
  v === null || v === undefined ? "—" : v.toFixed(2);

export const ms = (v: number | null | undefined): string =>
  v === null || v === undefined ? "—" : v < 1 ? `${v.toFixed(2)} ms` : v < 1000 ? `${v.toFixed(1)} ms` : `${(v / 1000).toFixed(2)} s`;

export const dateTime = (iso: string | null | undefined): string => {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return isNaN(d.getTime()) ? "—" : new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(d) + " UTC";
};

export const humanize = (s: string | null | undefined): string =>
  !s ? "—" : s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());

export const agentLabel = (a: string): string => a.replace(/Investigator$/, "").replace(/([a-z])([A-Z])/g, "$1 $2");
