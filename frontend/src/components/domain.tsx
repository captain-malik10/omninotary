import { useState } from "react";
import { Download, Eye, History, Upload } from "lucide-react";
import { openDocument, patch, toApiError, upload, type Row } from "../lib/api";
import { useAction, useList } from "../lib/hooks";
import { bytes, dt, label, localToIso } from "../lib/format";
import { toast } from "sonner";
import { Button, Input, Select, Textarea } from "./ui";
import { Modal } from "./overlays";
import { DataTable } from "./DataTable";
import { FileUpload } from "./misc";

export const DOC_CATEGORIES = [
  "identity", "original_document", "supporting", "draft", "final", "correspondence", "contract", "court_filing", "invoice", "other",
].map((c) => ({ value: c, label: label(c) }));

// ---------------------------------------------------------------- appointments
const ACTION_LABEL: Record<string, string> = {
  confirm: "Confirm", reschedule: "Reschedule", cancel: "Cancel", reject: "Reject", return_for_evidence: "Return for evidence",
};

export function AppointmentActions({ appt, notaries, compact }: { appt: Row; notaries: Row[]; compact?: boolean }) {
  const [action, setAction] = useState<string | null>(null);
  const actions: string[] = appt.allowed_actions ?? [];
  if (!actions.length) return <span className="text-xs text-slate-400">—</span>;
  return (
    <div className="flex flex-wrap gap-1" onClick={(e) => e.stopPropagation()}>
      {actions.map((a) => (
        <Button key={a} size="sm" variant={a === "confirm" ? "success" : a === "reject" || a === "cancel" ? "secondary" : "secondary"}
          onClick={() => setAction(a)}>{compact && a === "return_for_evidence" ? "Return" : ACTION_LABEL[a] ?? a}</Button>
      ))}
      {action && <TransitionDialog appt={appt} action={action} notaries={notaries} onClose={() => setAction(null)} />}
    </div>
  );
}

function toLocalInput(iso?: string) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function TransitionDialog({ appt, action, notaries, onClose }: { appt: Row; action: string; notaries: Row[]; onClose: () => void }) {
  const [notary, setNotary] = useState<string>(String(appt.notary ?? notaries[0]?.id ?? ""));
  const [fee, setFee] = useState<string>(appt.fee ?? "");
  const [start, setStart] = useState(toLocalInput(appt.start_at));
  const [reason, setReason] = useState("");
  const needsReason = action !== "confirm";
  const m = useAction(
    () => patch(`/appointments/${appt.id}`, {
      action,
      ...(action === "confirm" || action === "reschedule" ? { notary: Number(notary) } : {}),
      ...(action === "confirm" ? { fee } : {}),
      ...((action === "reschedule" || (action === "confirm" && start !== toLocalInput(appt.start_at))) ? { start_at: localToIso(start) } : {}),
      ...(needsReason ? { status_reason: reason } : {}),
    }),
    { success: `Appointment ${label(action).toLowerCase()} done`, onSuccess: onClose, silentCodes: [] },
  );
  const err = m.error;
  return (
    <Modal open onClose={onClose} title={`${ACTION_LABEL[action]} — ${appt.client_name}`} footer={
      <>
        <Button variant="secondary" onClick={onClose}>Close</Button>
        <Button loading={m.isPending} disabled={needsReason && !reason.trim()} onClick={() => m.mutate()}>{ACTION_LABEL[action]}</Button>
      </>
    }>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">{appt.service_name} · {dt(appt.start_at)}</p>
        {err && (err.status === 409) && (
          <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800">
            <b>{err.message}</b> <span className="font-mono text-xs">({err.code})</span>
          </div>
        )}
        {(action === "confirm" || action === "reschedule") && (
          <Select label="Notary" value={notary} onChange={(e) => setNotary(e.target.value)}
            options={notaries.map((n) => ({ value: n.id, label: n.full_name }))} />
        )}
        {action === "confirm" && <Input label="Fee (USD)" type="number" min="0" step="0.01" value={fee} onChange={(e) => setFee(e.target.value)} />}
        {(action === "confirm" || action === "reschedule") && (
          <Input label={action === "reschedule" ? "New start time" : "Start time"} type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
        )}
        {needsReason && <Textarea label="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} />}
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------- documents
export function DocButtons({ doc, portal = false }: { doc: Row; portal?: boolean }) {
  const base = portal ? `/portal/documents/${doc.id}` : `/documents/${doc.id}`;
  const [versions, setVersions] = useState(false);
  const go = async (disp: "inline" | "attachment") => {
    try { await openDocument(`${base}/download-url`, disp); } catch (e) { toast.error(toApiError(e).message); }
  };
  return (
    <span className="inline-flex gap-1" onClick={(e) => e.stopPropagation()}>
      <Button size="sm" variant="ghost" icon={<Eye className="h-3.5 w-3.5" />} onClick={() => go("inline")} aria-label={`Preview ${doc.title}`}>Preview</Button>
      <Button size="sm" variant="ghost" icon={<Download className="h-3.5 w-3.5" />} onClick={() => go("attachment")} aria-label={`Download ${doc.title}`}>Download</Button>
      <Button size="sm" variant="ghost" icon={<History className="h-3.5 w-3.5" />} onClick={() => setVersions(true)} aria-label={`Versions of ${doc.title}`}>v{doc.current_version_number}</Button>
      {versions && <VersionsModal docId={doc.id} title={doc.title} portal={portal} onClose={() => setVersions(false)} />}
    </span>
  );
}

function VersionsModal({ docId, title, portal, onClose }: { docId: number; title: string; portal: boolean; onClose: () => void }) {
  const q = useList(portal ? `/portal/documents/${docId}/versions` : `/documents/${docId}/versions`);
  return (
    <Modal open onClose={onClose} title={`Version history — ${title}`} wide>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error} columns={[
        { key: "version_number", header: "Version", render: (v) => <b>v{v.version_number}</b> },
        { key: "original_filename", header: "File" },
        { key: "size_bytes", header: "Size", render: (v) => bytes(v.size_bytes) },
        { key: "sha256", header: "SHA-256", render: (v) => <code className="text-[11px]">{v.sha256.slice(0, 16)}…</code> },
        { key: "change_note", header: "Note" },
        { key: "uploaded_by_name", header: "By" },
        { key: "created_at", header: "Uploaded", render: (v) => dt(v.created_at) },
      ]} />
    </Modal>
  );
}

/** Upload a new document (or a new version of `documentId`). Extra form fields are passed through. */
export function UploadDialog({ open, onClose, title = "Upload document", fixed = {}, documentId, defaultCategory = "other",
  path = "/documents/upload", allowVisibility = true }: {
  open: boolean; onClose: () => void; title?: string; fixed?: Record<string, unknown>; documentId?: number;
  defaultCategory?: string; path?: string; allowVisibility?: boolean;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [category, setCategory] = useState(defaultCategory);
  const [tags, setTags] = useState("");
  const [folder, setFolder] = useState("");
  const [visibility, setVisibility] = useState("staff_only");
  const [note, setNote] = useState("");
  const m = useAction(() => upload(path, {
    file, ...fixed, ...(documentId ? { document: documentId, change_note: note } :
      { title: docTitle || file?.name, category, tags, folder, ...(allowVisibility ? { visibility } : {}), change_note: note }),
  }), { success: documentId ? "New version uploaded" : "Document uploaded", onSuccess: () => { setFile(null); onClose(); } });
  return (
    <Modal open={open} onClose={onClose} title={title} footer={
      <>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button icon={<Upload className="h-4 w-4" />} disabled={!file} loading={m.isPending} onClick={() => m.mutate()}>Upload</Button>
      </>
    }>
      <div className="space-y-3">
        <FileUpload file={file} onFile={setFile} />
        {!documentId && (
          <>
            <Input label="Title" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} placeholder={file?.name} />
            <Select label="Category" value={category} onChange={(e) => setCategory(e.target.value)} options={DOC_CATEGORIES} />
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Tags (comma separated)" value={tags} onChange={(e) => setTags(e.target.value)} />
              <Input label="Folder" value={folder} onChange={(e) => setFolder(e.target.value)} />
            </div>
            {allowVisibility && (
              <Select label="Visibility" value={visibility} onChange={(e) => setVisibility(e.target.value)}
                options={[{ value: "staff_only", label: "Staff only" }, { value: "client_visible", label: "Visible to client" }]} />
            )}
          </>
        )}
        <Input label="Change note" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
    </Modal>
  );
}

export function useStaff(role?: string) {
  return useList("/users", role ? { role, is_active: true } : { is_active: true });
}
