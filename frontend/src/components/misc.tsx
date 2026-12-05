import { useRef, useState, type ReactNode } from "react";
import { useLastUpdated } from "../lib/hooks";
import { AlertOctagon, FlaskConical, UploadCloud } from "lucide-react";
import type { ApiError } from "../lib/api";
import { dt, label } from "../lib/format";
import { StatusPill } from "./StatusPill";
import { cx } from "./ui";

export function DemoBadge({ kind = "DEMO", title }: { kind?: "DEMO" | "TEST MODE"; title?: string }) {
  return (
    <span title={title ?? (kind === "DEMO" ? "Demo / mock integration — no legal validity" : "Test mode — no funds move")}
      className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-800">
      <FlaskConical className="h-3 w-3" aria-hidden /> {kind}
    </span>
  );
}

export function DemoBanner() {
  return (
    <div className="bg-amber-400 px-3 py-1 text-center text-xs font-medium text-navy" role="note">
      Demo environment — no legal validity is claimed. Identity checks, SMS, payments and e-signatures are simulated.
    </div>
  );
}

/** Shows the structured 409 error {"error":{code,message,details}} with EVERY item of details.missing. */
export function BlockedActionAlert({ error, onDismiss }: { error: ApiError | null | undefined; onDismiss?: () => void }) {
  if (!error) return null;
  const missing = error.missing;
  const other = Object.entries(error.details).filter(([k]) => k !== "missing");
  return (
    <div role="alert" className="mb-4 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-900">
      <div className="flex items-start gap-2">
        <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-red-600" aria-hidden />
        <div className="flex-1">
          <p className="font-semibold">{error.message}</p>
          <p className="mt-0.5 font-mono text-xs text-red-700">{error.code} · HTTP {error.status}</p>
          {missing.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {missing.map((m, i) => (
                <li key={i}><span className="font-medium">{m.message}</span> <span className="font-mono text-xs text-red-700">({m.code})</span></li>
              ))}
            </ul>
          )}
          {missing.length === 0 && other.length > 0 && (
            <ul className="mt-2 list-disc pl-5">
              {other.map(([k, v]) => <li key={k}><span className="font-mono text-xs">{k}</span>: {JSON.stringify(v)}</li>)}
            </ul>
          )}
        </div>
        {onDismiss && <button onClick={onDismiss} className="text-xs underline">Dismiss</button>}
      </div>
    </div>
  );
}

export const MAX_UPLOAD = 10 * 1024 * 1024;
export const ALLOWED_EXT = ["pdf", "png", "jpg", "jpeg", "docx"];

/** File picker with client-side type and 10 MB checks (the server validates again, including magic bytes). */
export function FileUpload({ onFile, file, label: text = "Choose a file", multiple = false, onFiles }: {
  onFile?: (f: File | null) => void; onFiles?: (f: File[]) => void; file?: File | null; label?: string; multiple?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState("");
  const check = (list: FileList | null) => {
    const files = Array.from(list ?? []);
    for (const f of files) {
      const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
      if (!ALLOWED_EXT.includes(ext)) { setErr(`.${ext} is not allowed (pdf, png, jpg, jpeg, docx).`); return; }
      if (f.size > MAX_UPLOAD) { setErr(`${f.name} is larger than 10 MB.`); return; }
    }
    setErr("");
    if (multiple) onFiles?.(files);
    else onFile?.(files[0] ?? null);
  };
  return (
    <div>
      <button type="button" onClick={() => ref.current?.click()}
        className="flex w-full items-center gap-3 rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-left text-sm hover:border-brand">
        <UploadCloud className="h-6 w-6 text-brand" aria-hidden />
        <span>
          <span className="font-medium text-slate-800">{file ? file.name : text}</span>
          <span className="block text-xs text-slate-500">PDF, PNG, JPG or DOCX · max 10 MB</span>
        </span>
      </button>
      <input ref={ref} type="file" className="sr-only" aria-label={text} multiple={multiple}
        accept=".pdf,.png,.jpg,.jpeg,.docx" onChange={(e) => check(e.target.files)} />
      {err && <p className="mt-1 text-xs text-red-700" role="alert">{err}</p>}
    </div>
  );
}

export interface TimelineItem { at: string; title: ReactNode; status?: string; body?: ReactNode }
export function Timeline({ items }: { items: TimelineItem[] }) {
  if (!items.length) return <p className="text-sm text-slate-500">No activity yet.</p>;
  return (
    <ol className="relative ml-2 border-l border-slate-200">
      {items.map((it, i) => (
        <li key={i} className="mb-4 ml-4">
          <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-brand" aria-hidden />
          <p className="text-xs text-slate-500">{dt(it.at)}</p>
          <p className="text-sm font-medium text-slate-900">{it.title} {it.status && <StatusPill status={it.status} />}</p>
          {it.body && <div className="text-sm text-slate-600">{it.body}</div>}
        </li>
      ))}
    </ol>
  );
}

export function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cx("inline-flex rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-700", className)}>{children}</span>;
}

export const humanAction = (a: string) => label(a.split(".").slice(-1)[0]);

/** "Updated just now / 12 s ago" with a live dot; data refreshes every 20 s (paused when the tab is hidden). */
export function LiveIndicator({ prefixes }: { prefixes: string[] }) {
  const { latest, fetching } = useLastUpdated(prefixes);
  const secs = latest ? Math.max(0, Math.round((Date.now() - latest) / 1000)) : null;
  const text = fetching ? "Updating…" : secs === null ? "Loading…" : secs < 5 ? "Updated just now" : secs < 120 ? `Updated ${secs} s ago` : `Updated ${Math.round(secs / 60)} min ago`;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800" aria-live="polite" data-testid="live-indicator">
      <span className={`h-2 w-2 rounded-full ${fetching ? "animate-pulse bg-brand" : "bg-success"}`} aria-hidden />
      {text}
    </span>
  );
}
