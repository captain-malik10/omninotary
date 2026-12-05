import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { post } from "../../lib/api";
import { useAction, useList, useOne } from "../../lib/hooks";
import { d, dt, label } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, KV, PageHeader, Select, Spinner, Textarea } from "../../components/ui";
import { Modal } from "../../components/overlays";
import { DocButtons, UploadDialog } from "../../components/domain";
import { NotFound } from "../lawyer/Lawyer";

const CONSENTS = ["data_processing", "electronic_communication", "sms_notifications", "demo_esignature", "terms_of_service"];

export function ClientsPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState("");
  const q = useList("/clients", status ? { identification_status: status } : {});
  const [creating, setCreating] = useState(false);
  return (
    <div>
      <PageHeader title="Clients & intake" subtitle="Individual and business profiles, identification status, consents and linked matters."
        actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>New client</Button>} />
      <Card>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} onRowClick={(r) => navigate(`/clients/${r.id}`)}
          searchKeys={(r) => `${r.display_name} ${r.email} ${r.phone}`}
          toolbar={<Select aria-label="ID status" className="w-48" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All ID statuses"
            options={["unverified", "pending", "verified", "rejected", "expired"].map((s) => ({ value: s, label: label(s) }))} />}
          columns={[
            { key: "display_name", header: "Client", render: (r) => <b>{r.display_name}</b> },
            { key: "client_type", header: "Type", render: (r) => label(r.client_type) },
            { key: "email", header: "Email", hideOnMobile: true }, { key: "phone", header: "Phone", hideOnMobile: true },
            { key: "identification_status", header: "ID status", render: (r) => <StatusPill status={r.identification_status} /> },
            { key: "matters", header: "Matters", render: (r) => (r.matters ?? []).length },
            { key: "portal_user", header: "Portal", render: (r) => (r.portal_user ? "yes" : "—"), hideOnMobile: true },
          ]} />
      </Card>
      {creating && <NewClientModal onClose={() => setCreating(false)} onCreated={(id) => navigate(`/clients/${id}`)} />}
    </div>
  );
}

function NewClientModal({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const [f, setF] = useState({ client_type: "individual", full_name: "", company_name: "", email: "", phone: "", address: "", notes: "" });
  const [consents, setConsents] = useState<string[]>(["data_processing"]);
  const m = useAction(async () => {
    const c = await post("/clients", f);
    for (const ct of consents) await post("/consents", { client: c.id, consent_type: ct, granted: true });
    return c;
  }, { success: "Client created", onSuccess: (c) => onCreated(c.id) });
  return (
    <Modal open onClose={onClose} title="Client intake" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!f.full_name} loading={m.isPending} onClick={() => m.mutate()}>Create</Button></>}>
      <div className="space-y-3">
        <Select label="Type" value={f.client_type} onChange={(e) => setF({ ...f, client_type: e.target.value })} options={[{ value: "individual", label: "Individual" }, { value: "business", label: "Business" }]} />
        <Input label={f.client_type === "business" ? "Contact person" : "Full name"} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        {f.client_type === "business" && <Input label="Company name" value={f.company_name} onChange={(e) => setF({ ...f, company_name: e.target.value })} />}
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Email" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <Input label="Phone" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
        </div>
        <Textarea label="Address" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />
        <fieldset>
          <legend className="label">Consents recorded</legend>
          {CONSENTS.map((c) => (
            <label key={c} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={consents.includes(c)} onChange={(e) => setConsents(e.target.checked ? [...consents, c] : consents.filter((x) => x !== c))} /> {label(c)}
            </label>
          ))}
        </fieldset>
      </div>
    </Modal>
  );
}

export function ClientDetail() {
  const { id } = useParams();
  const q = useOne(`/clients/${id}`);
  const checks = useList("/identity-checks", { client: id });
  const appts = useList("/appointments", { client: id });
  const docs = useList("/documents", { client: id });
  const [uploading, setUploading] = useState(false);
  const [idForm, setIdForm] = useState({ id_type: "national_id", id_number: "" });
  const submitId = useAction(() => post("/identity-checks", { client: Number(id), ...idForm }), { success: "Identity check submitted", onSuccess: () => setIdForm({ ...idForm, id_number: "" }) });
  const c = q.data;
  if (q.isError) return <NotFound what="Client" back="/clients" />;
  if (!c) return <Spinner />;
  return (
    <div>
      <PageHeader title={c.display_name} subtitle={<span>{label(c.client_type)} · ID <StatusPill status={c.identification_status} /></span>}
        actions={<Link to="/clients"><Button variant="secondary">All clients</Button></Link>} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Profile">
          <KV items={[["Email", c.email], ["Phone", c.phone], ["Address", c.address], ["Portal account", c.portal_user ? "yes" : "no"], ["Created", dt(c.created_at)], ["Notes", c.notes]]} />
          <h3 className="mb-1 mt-4 text-sm font-semibold">Consents</h3>
          <ul className="text-sm">{(c.consents ?? []).map((x: Record<string, unknown>) => <li key={String(x.id)}>{label(String(x.consent_type))}: {x.granted ? "granted" : "not granted"} · {dt(String(x.granted_at ?? ""))}</li>)}</ul>
        </Card>
        <Card title="Linked matters">
          {(c.matters ?? []).length === 0 ? <p className="text-sm text-slate-500">No matters.</p> : (
            <ul className="space-y-1 text-sm">{c.matters.map((m: Record<string, string>) => <li key={m.id}><Link className="hover:underline" to={`/matters/${m.id}`}><span className="font-mono">{m.matter_number}</span> {m.title}</Link> <StatusPill status={m.status} /></li>)}</ul>
          )}
        </Card>
        <Card title="Identity checks">
          <div className="mb-3 flex flex-wrap items-end gap-2">
            <Select label="ID type" value={idForm.id_type} onChange={(e) => setIdForm({ ...idForm, id_type: e.target.value })} options={["national_id", "passport", "drivers_license", "residence_permit"].map((v) => ({ value: v, label: label(v) }))} />
            <Input label="ID number (synthetic)" placeholder="DEMO-ID-0123" value={idForm.id_number} onChange={(e) => setIdForm({ ...idForm, id_number: e.target.value })} />
            <Button disabled={!idForm.id_number} loading={submitId.isPending} onClick={() => submitId.mutate()}>Submit</Button>
          </div>
          <DataTable rows={checks.data} loading={checks.isLoading} empty="No checks." columns={[
            { key: "created_at", header: "Submitted", render: (r) => d(r.created_at) }, { key: "id_type", header: "Type", render: (r) => label(r.id_type) },
            { key: "id_number_masked", header: "Number", render: (r) => <code>{r.id_number_masked}</code> },
            { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> }, { key: "expires_at", header: "Expires", render: (r) => d(r.expires_at) },
          ]} />
        </Card>
        <Card title="Appointments">
          <DataTable rows={appts.data} loading={appts.isLoading} empty="No appointments." columns={[
            { key: "start_at", header: "When", render: (r) => dt(r.start_at), sortValue: (r) => r.start_at },
            { key: "service_name", header: "Service" }, { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
          ]} />
        </Card>
        <Card title="Documents" className="lg:col-span-2" actions={<Button onClick={() => setUploading(true)}>Upload</Button>}>
          <DataTable rows={docs.data} loading={docs.isLoading} empty="No documents." columns={[
            { key: "title", header: "Title" }, { key: "category", header: "Category", render: (r) => label(r.category) },
            { key: "visibility", header: "Visibility", render: (r) => label(r.visibility) },
            { key: "a", header: "", render: (r) => <DocButtons doc={r} /> },
          ]} />
        </Card>
      </div>
      <UploadDialog open={uploading} onClose={() => setUploading(false)} fixed={{ client: id }} />
    </div>
  );
}
