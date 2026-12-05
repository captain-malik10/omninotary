import { useState } from "react";
import { Download } from "lucide-react";
import { downloadBlob, toApiError } from "../../lib/api";
import { useList } from "../../lib/hooks";
import { dt } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { Button, Card, Input, PageHeader } from "../../components/ui";
import { Modal } from "../../components/overlays";
import { toast } from "sonner";
import type { Row } from "../../lib/api";

/** Reporting + audit log with filters (action, actor, object type, date range) and CSV exports. */
export function ReportsPage() {
  const [f, setF] = useState({ action: "", actor: "", object_type: "", date_from: "", date_to: "" });
  const [applied, setApplied] = useState(f);
  const params: Record<string, string> = {};
  Object.entries(applied).forEach(([k, v]) => {
    if (v) params[k] = k.startsWith("date_") ? new Date(v + (k === "date_to" ? "T23:59:59" : "T00:00:00")).toISOString() : v;
  });
  const q = useList("/audit-events", params);
  const [show, setShow] = useState<Row | null>(null);
  const exp = (path: string, name: string, p: Record<string, string>) => downloadBlob(path, name, p).catch((e) => toast.error(toApiError(e).message));
  return (
    <div>
      <PageHeader title="Reports & audit log" subtitle="Every state change is recorded. Filter, inspect and export."
        actions={<>
          <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={() => exp("/reports/export", "operational-report.csv", {})}>Operational report (CSV)</Button>
          <Button icon={<Download className="h-4 w-4" />} onClick={() => exp("/audit-events/export", "audit-events.csv", params)}>Export filtered audit (CSV)</Button>
        </>} />
      <Card>
        <form className="mb-4 grid gap-2 sm:grid-cols-6 sm:items-end" onSubmit={(e) => { e.preventDefault(); setApplied(f); }}>
          <Input label="Action contains" placeholder="e.g. appointment." value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })} />
          <Input label="Actor (email or id)" value={f.actor} onChange={(e) => setF({ ...f, actor: e.target.value })} />
          <Input label="Object type" placeholder="matters.LegalMatter" value={f.object_type} onChange={(e) => setF({ ...f, object_type: e.target.value })} />
          <Input label="From" type="date" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} />
          <Input label="To" type="date" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} />
          <Button type="submit">Apply filters</Button>
        </form>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} pageSize={20} onRowClick={setShow} columns={[
          { key: "created_at", header: "When", render: (r) => dt(r.created_at), sortValue: (r) => r.created_at },
          { key: "action", header: "Action", render: (r) => <code className="text-xs">{r.action}</code> },
          { key: "actor_email", header: "Actor", render: (r) => r.actor_email || "system" },
          { key: "actor_role", header: "Role", hideOnMobile: true },
          { key: "object_type", header: "Object", render: (r) => `${r.object_type.split(".").pop() ?? ""} #${r.object_id}`, hideOnMobile: true },
          { key: "object_repr", header: "Summary", hideOnMobile: true },
        ]} />
      </Card>
      {show && (
        <Modal open onClose={() => setShow(null)} title={show.action} wide>
          <pre className="max-h-96 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{JSON.stringify(show, null, 2)}</pre>
        </Modal>
      )}
    </div>
  );
}
