import { useEffect, useRef, useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { Button, Textarea, cx } from "./ui";

/** Accessible modal / drawer: role=dialog, aria-modal, Escape closes, focus moved inside and restored. */
export function Modal({ open, onClose, title, children, footer, drawer = false, wide = false }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; drawer?: boolean; wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    setTimeout(() => {
      const el = ref.current?.querySelector<HTMLElement>("input,select,textarea,button:not([data-close])");
      (el ?? ref.current)?.focus();
    }, 10);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex" role="presentation">
      <div className="absolute inset-0 bg-navy/60" onClick={onClose} aria-hidden />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className={cx(
          "relative z-10 flex max-h-full flex-col bg-white shadow-xl",
          drawer ? "ml-auto h-full w-full max-w-xl" : cx("m-auto mx-2 w-full rounded-xl sm:mx-auto max-h-[92vh]", wide ? "max-w-3xl" : "max-w-lg"),
        )}
      >
        <div className="flex items-center justify-between border-b px-4 py-3">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button data-close onClick={onClose} className="rounded p-1 hover:bg-slate-100" aria-label="Close dialog"><X className="h-5 w-5" /></button>
        </div>
        <div className="flex-1 overflow-y-auto p-4">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t px-4 py-3">{footer}</div>}
      </div>
    </div>
  );
}

export const Drawer = (p: Parameters<typeof Modal>[0]) => <Modal {...p} drawer />;

/** Confirmation dialog, optionally requiring a reason (reject, cancel, …). */
export function ConfirmDialog({ open, onClose, onConfirm, title, message, confirmLabel = "Confirm", danger, reason, loading }: {
  open: boolean; onClose: () => void; onConfirm: (reason: string) => void; title: string; message?: ReactNode;
  confirmLabel?: string; danger?: boolean; reason?: "required" | "optional"; loading?: boolean;
}) {
  const [text, setText] = useState("");
  useEffect(() => { if (open) setText(""); }, [open]);
  const blocked = reason === "required" && !text.trim();
  return (
    <Modal open={open} onClose={onClose} title={title} footer={
      <>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} disabled={blocked} loading={loading} onClick={() => onConfirm(text.trim())}>{confirmLabel}</Button>
      </>
    }>
      {message && <div className="mb-3 text-sm text-slate-600">{message}</div>}
      {reason && <Textarea label={reason === "required" ? "Reason (required)" : "Comment (optional)"} value={text} onChange={(e) => setText(e.target.value)} />}
    </Modal>
  );
}

export function Tabs({ tabs, active, onChange }: { tabs: { id: string; label: ReactNode }[]; active: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" aria-label="Sections" className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={active === t.id} onClick={() => onChange(t.id)}
          className={cx("whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
            active === t.id ? "border-brand text-brand-dark" : "border-transparent text-slate-500 hover:text-slate-800")}>
          {t.label}
        </button>
      ))}
    </div>
  );
}
