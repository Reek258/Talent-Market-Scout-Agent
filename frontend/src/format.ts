export function fmtMoney(value: number | null | undefined, currency: string): string {
  if (value == null) return "n/a";
  const n = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(value);
  return `${n} ${currency}`.trim();
}

export function pct(share: number): string {
  return `${Math.round(share * 100)}%`;
}

export function outlookClass(value: string): string {
  if (value === "Favourable") return "outlook-good";
  if (value === "Competitive") return "outlook-warn";
  if (value === "Hard to fill") return "outlook-hard";
  return "";
}
