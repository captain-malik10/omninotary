import { format, formatDistanceToNow, parseISO } from "date-fns";

export function dt(v?: string | null, pattern = "dd MMM yyyy, HH:mm") {
  if (!v) return "—";
  try {
    return format(parseISO(v), pattern);
  } catch {
    return v;
  }
}

export const d = (v?: string | null) => dt(v, "dd MMM yyyy");
export const time = (v?: string | null) => dt(v, "HH:mm");

export function ago(v?: string | null) {
  if (!v) return "—";
  try {
    return formatDistanceToNow(parseISO(v), { addSuffix: true });
  } catch {
    return v;
  }
}

export function money(v: string | number | null | undefined, currency = "USD") {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "number" ? v : Number(v);
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(n);
}

export function label(v?: string | null) {
  if (!v) return "—";
  return v.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

/** datetime-local input value → ISO string with the browser offset. */
export function localToIso(v: string) {
  return v ? new Date(v).toISOString() : v;
}

export function bytes(n?: number) {
  if (!n) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
