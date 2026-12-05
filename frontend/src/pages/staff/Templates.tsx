import { useEffect, useState } from "react";
import { Eye, FileDown, Plus, Save, Send } from "lucide-react";
import { patch, post, type Row } from "../../lib/api";
import { useAction, useList } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { label } from "../../lib/format";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, PageHeader, Select, Textarea } from "../../components/ui";
import { DemoBadge } from "../../components/misc";
import { DocButtons, useStaff } from "../../components/domain";
import { ApprovalButtons } from "../lawyer/Lawyer";

/** Template editor: fields, draft render, submit for review, approve, final PDF export (DEMO watermark). */
export function TemplatesPage() {
  const { user } = useAuth();
  const q = useList("/templates");
  const [sel, setSel] = useState<Row | null>(null);
  const current = (q.data ?? []).find((t) => t.id === sel?.id) ?? sel;
  return (
    <div>
      <PageHeader title="Document templates" subtitle="Template fields → draft → review → approval → final PDF export."
        actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setSel({ id: 0, name: "", category: "affidavit", body: "", fields: [], status: "draft" })}>New template</Button>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Templates">
          <ul className="space-y-1">
            {(q.data ?? []).map((t) => (
              <li key={t.id}>
                <button onClick={() => setSel(t)} className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-100 ${current?.id === t.id ? "bg-sky-50" : ""}`}>
                  <span>{t.name} <span className="text-xs text-slate-500">v{t.version}</span></span><StatusPill status={t.status} />
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <div className="lg:col-span-2">{current ? <Editor key={current.id} t={current} canEdit={["lawyer", "firm_admin", "notary"].includes(user?.role ?? "")} onSaved={setSel} /> :
          <Card><p className="text-sm text-slate-500">Select a template.</p></Card>}</div>
      </div>
    </div>
  );
}

function Editor({ t, canEdit, onSaved }: { t: Row; canEdit: boolean; onSaved: (t: Row) => void }) {
  const [f, setF] = useState({ name: t.name, category: t.category, body: t.body, fields: (t.fields ?? []).map((x: Row) => x.name).join(", ") });
  const [values, setValues] = useState<Record<string, string>>({});
  const [rendered, setRendered] = useState("");
  const [approver, setApprover] = useState("");
  const [exported, setExported] = useState<Row | null>(null);
  const staff = useStaff();
  const clients = useList("/clients");
  const [client, setClient] = useState("");
  const approvals = useList(t.id ? "/approvals" : null, { template: t.id, status: "pending" });
  const fieldNames = f.fields.split(",").map((s: string) => s.trim()).filter(Boolean);
  useEffect(() => setRendered(""), [t.id]);

  const body = { name: f.name, category: f.category, body: f.body, fields: fieldNames.map((n: string) => ({ name: n, label: label(n), required: true })) };
  const save = useAction(() => (t.id ? patch(`/templates/${t.id}`, body) : post("/templates", body)), { success: "Template saved", onSuccess: onSaved });
  const render = useAction(() => post(`/templates/${t.id}/render`, { values }), { onSuccess: (r) => setRendered(r.rendered) });
  const submit = useAction(() => post(`/templates/${t.id}/submit-review`, { approver: Number(approver) }), { success: "Submitted for review" });
  const exp = useAction(() => post(`/templates/${t.id}/export-pdf`, { values, client: client ? Number(client) : null }), {
    success: "Final PDF generated", onSuccess: setExported,
  });
  return (
    <div className="space-y-4">
      <Card title={t.id ? `${t.name} · v${t.version}` : "New template"} actions={<StatusPill status={t.status} />}>
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Name" value={f.name} disabled={!canEdit} onChange={(e) => setF({ ...f, name: e.target.value })} />
            <Select label="Category" value={f.category} disabled={!canEdit} onChange={(e) => setF({ ...f, category: e.target.value })}
              options={["affidavit", "acknowledgment", "power_of_attorney", "contract", "letter", "certificate", "other"].map((c) => ({ value: c, label: label(c) }))} />
          </div>
          <Input label="Fields (comma separated)" hint="Use them in the body as {{field_name}}" value={f.fields} disabled={!canEdit} onChange={(e) => setF({ ...f, fields: e.target.value })} />
          <Textarea label="Body" rows={7} className="font-mono" value={f.body} disabled={!canEdit} onChange={(e) => setF({ ...f, body: e.target.value })} />
          {canEdit && <Button icon={<Save className="h-4 w-4" />} loading={save.isPending} disabled={!f.name || !f.body} onClick={() => save.mutate()}>Save{t.id && t.status !== "draft" ? " (creates new draft version)" : ""}</Button>}
        </div>
      </Card>
      {t.id > 0 && (
        <>
          <Card title="Fill fields & preview draft">
            <div className="grid gap-3 sm:grid-cols-2">
              {(t.fields ?? []).map((x: Row) => <Input key={x.name} label={x.label ?? label(x.name)} value={values[x.name] ?? ""} onChange={(e) => setValues({ ...values, [x.name]: e.target.value })} />)}
            </div>
            <Button className="mt-3" variant="secondary" icon={<Eye className="h-4 w-4" />} loading={render.isPending} onClick={() => render.mutate()}>Render draft</Button>
            {rendered && <pre className="mt-3 whitespace-pre-wrap rounded-lg border bg-slate-50 p-3 text-sm">{rendered}</pre>}
          </Card>
          <Card title="Review & approval">
            {t.status === "draft" && (
              <div className="flex flex-wrap items-end gap-2">
                <Select label="Approver" value={approver} onChange={(e) => setApprover(e.target.value)} placeholder="Select…"
                  options={(staff.data ?? []).filter((u) => ["lawyer", "firm_admin", "notary"].includes(u.role)).map((u) => ({ value: u.id, label: u.full_name }))} />
                <Button icon={<Send className="h-4 w-4" />} disabled={!approver} loading={submit.isPending} onClick={() => submit.mutate()}>Submit for review</Button>
              </div>
            )}
            {t.status === "in_review" && (approvals.data ?? []).map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>Awaiting {a.approver_name} (requested by {a.requested_by_name})</span><ApprovalButtons a={a} />
              </div>
            ))}
            {t.status === "approved" && (
              <div className="space-y-3">
                <p className="flex items-center gap-2 text-sm">Approved — final PDFs carry the watermark <DemoBadge /> “DEMO — not a legally valid notarization”.</p>
                <div className="flex flex-wrap items-end gap-2">
                  <Select label="Client (optional)" value={client} onChange={(e) => setClient(e.target.value)} placeholder="—" options={(clients.data ?? []).map((c) => ({ value: c.id, label: c.display_name }))} />
                  <Button icon={<FileDown className="h-4 w-4" />} loading={exp.isPending} onClick={() => exp.mutate()}>Export final PDF</Button>
                </div>
                {exported && <p className="flex flex-wrap items-center gap-2 text-sm">Generated <b>{exported.title}</b> <DocButtons doc={exported} /></p>}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
