import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarPlus, CreditCard, FileDown, Send, ShieldCheck, Upload } from "lucide-react";
import { openDocument, post, toApiError, upload, type Row } from "../../lib/api";
import { useAction, useList, useOne } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { d, dt, label, money } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, KV, PageHeader, Select, Spinner, StatCard, Textarea } from "../../components/ui";
import { ConfirmDialog, Modal } from "../../components/overlays";
import { DemoBadge, FileUpload, LiveIndicator, Timeline } from "../../components/misc";
import { DocButtons, UploadDialog } from "../../components/domain";
import { SlotPicker } from "../../components/SlotPicker";
import { toast } from "sonner";

// ---------------------------------------------------------------- overview
export function PortalOverview() {
  const { user } = useAuth();
  const me = useOne("/portal/me");
  const timeline = useOne<{ events: Row[] }>("/portal/timeline");
  const appts = useList("/portal/appointments");
  const invoices = useList("/portal/invoices");
  const requests = useList("/portal/document-requests");
  const upcoming = (appts.data ?? []).filter((a) => new Date(a.start_at) > new Date() && ["requested", "confirmed", "rescheduled"].includes(a.status));
  const unpaid = (invoices.data ?? []).filter((i) => ["issued", "partially_paid"].includes(i.status));
  const openReq = (requests.data ?? []).filter((r) => r.status === "requested");
  return (
    <div>
      <PageHeader title={`Welcome, ${user?.full_name}`} subtitle={user?.tenant?.name} actions={<><LiveIndicator prefixes={["/portal/"]} /><Link to="/portal/bookings"><Button icon={<CalendarPlus className="h-4 w-4" />}>Book a service</Button></Link></>} />
      <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Upcoming bookings" value={upcoming.length} />
        <StatCard label="Identity status" value={<StatusPill status={me.data?.identification_status} />} tone="warning" />
        <StatCard label="Invoices to pay" value={unpaid.length} tone={unpaid.length ? "warning" : "success"} />
        <StatCard label="Requested uploads" value={openReq.length} tone={openReq.length ? "danger" : "success"} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Status timeline" className="lg:col-span-2">
          {timeline.isLoading ? <Spinner /> : (
            <Timeline items={(timeline.data?.events ?? []).slice(0, 25).map((e) => ({
              at: e.at, title: `${label(e.object_type)} · ${e.summary}`, status: e.status,
            }))} />
          )}
        </Card>
        <Card title="Next steps">
          <ul className="space-y-2 text-sm">
            {openReq.map((r) => <li key={r.id}>📄 <Link className="text-brand-dark underline" to="/portal/documents">Upload: {r.title}</Link></li>)}
            {unpaid.map((i) => <li key={i.id}>💳 <Link className="text-brand-dark underline" to="/portal/invoices">Pay {i.invoice_number} ({money(i.balance_due, i.currency)})</Link></li>)}
            {me.data && me.data.identification_status !== "verified" && <li>🪪 <Link className="text-brand-dark underline" to="/portal/identity">Identity: {label(me.data.identification_status)}</Link></li>}
            {upcoming.map((a) => <li key={a.id}>📅 {a.service_name} · {dt(a.start_at)} <StatusPill status={a.status} /></li>)}
            {!openReq.length && !unpaid.length && !upcoming.length && <li className="text-slate-500">Nothing pending. 🎉</li>}
          </ul>
        </Card>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- bookings
export function PortalBookings() {
  const { user } = useAuth();
  const slug = user?.tenant?.slug ?? "";
  const q = useList("/portal/appointments");
  const services = useList("/services");
  const offices = useOne<Row>(slug ? `/public/${slug}` : null);
  const [booking, setBooking] = useState(false);
  const [cancel, setCancel] = useState<Row | null>(null);
  const [f, setF] = useState({ service: "", office: "", start_at: "", mode: "in_person", notes: "" });
  const book = useAction(() => post("/portal/appointments", { ...f, service: Number(f.service), office: f.office ? Number(f.office) : null }), {
    success: "Booking requested — the office will confirm", onSuccess: () => { setBooking(false); setF({ ...f, start_at: "", notes: "" }); },
  });
  const doCancel = useAction((reason: string) => post(`/portal/appointments/${cancel!.id}/cancel`, { status_reason: reason }), {
    success: "Booking cancelled", onSuccess: () => setCancel(null),
  });
  const svc = (services.data ?? []).find((s) => String(s.id) === f.service);
  return (
    <div>
      <PageHeader title="My bookings" actions={<Button icon={<CalendarPlus className="h-4 w-4" />} onClick={() => setBooking(true)}>Book a service</Button>} />
      <Card>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} empty="No bookings yet." columns={[
          { key: "start_at", header: "When", render: (r) => dt(r.start_at), sortValue: (r) => r.start_at },
          { key: "service_name", header: "Service" },
          { key: "notary_name", header: "Notary", render: (r) => r.notary_name ?? "to be assigned" },
          { key: "status", header: "Status", render: (r) => <span title={r.status_reason}><StatusPill status={r.status} /></span> },
          { key: "status_reason", header: "Note", render: (r) => r.status_reason || "—", hideOnMobile: true },
          { key: "fee", header: "Fee", render: (r) => (r.fee ? money(r.fee) : "—") },
          { key: "a", header: "", render: (r) => ["requested", "confirmed", "rescheduled", "returned_for_evidence"].includes(r.status) &&
            <Button size="sm" variant="secondary" onClick={() => setCancel(r)}>Cancel</Button> },
        ]} />
      </Card>
      <Modal open={booking} onClose={() => setBooking(false)} title="Book a service" wide footer={
        <><Button variant="secondary" onClick={() => setBooking(false)}>Close</Button><Button disabled={!f.service || !f.start_at} loading={book.isPending} onClick={() => book.mutate()}>Request booking</Button></>
      }>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-3">
            <Select label="Service" value={f.service} onChange={(e) => setF({ ...f, service: e.target.value, start_at: "" })} placeholder="Select…"
              options={(services.data ?? []).map((s) => ({ value: s.id, label: `${s.name} — ${money(s.base_price)}` }))} />
            {svc && <p className="text-xs text-slate-500">Bring: {(svc.required_documents ?? []).map(label).join(", ") || "nothing special"} · {svc.duration_minutes} min</p>}
            <Select label="Office" value={f.office} onChange={(e) => setF({ ...f, office: e.target.value })} placeholder="Any office"
              options={(offices.data?.offices ?? []).map((o: Row) => ({ value: o.id, label: o.name }))} />
            <Select label="Mode" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}
              options={(svc?.modes ?? ["in_person"]).map((m: string) => ({ value: m, label: m === "remote_demo" ? "Remote (DEMO — not legally valid)" : label(m) }))} />
            <Textarea label="Notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
          </div>
          <SlotPicker slug={slug} serviceId={f.service} value={f.start_at} onChange={(v) => setF({ ...f, start_at: v })} />
        </div>
      </Modal>
      <ConfirmDialog open={!!cancel} onClose={() => setCancel(null)} title="Cancel booking" danger reason="required" confirmLabel="Cancel booking"
        loading={doCancel.isPending} onConfirm={(r) => doCancel.mutate(r)} />
    </div>
  );
}

// ---------------------------------------------------------------- identity
export function PortalIdentity() {
  const me = useOne("/portal/me");
  const q = useList("/portal/identity-checks");
  const [f, setF] = useState({ id_type: "passport", id_number: "" });
  const [file, setFile] = useState<File | null>(null);
  const submit = useAction(() => upload("/portal/identity-checks", { ...f, evidence_file: file }), {
    success: "Identity evidence submitted for review", onSuccess: () => { setFile(null); setF({ ...f, id_number: "" }); },
  });
  return (
    <div>
      <PageHeader title="Identity verification" subtitle={<span>Current status: <StatusPill status={me.data?.identification_status} /></span>} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Submit ID evidence">
          <div className="space-y-3">
            <p className="text-xs text-amber-700">Demo environment: use synthetic numbers such as <code>DEMO-ID-0099</code>. Only a masked number is stored.</p>
            <Select label="ID type" value={f.id_type} onChange={(e) => setF({ ...f, id_type: e.target.value })}
              options={["national_id", "passport", "drivers_license", "residence_permit", "other"].map((v) => ({ value: v, label: label(v) }))} />
            <Input label="ID number" value={f.id_number} onChange={(e) => setF({ ...f, id_number: e.target.value })} />
            <FileUpload file={file} onFile={setFile} label="Scan of your ID (evidence)" />
            <Button icon={<ShieldCheck className="h-4 w-4" />} disabled={!f.id_number} loading={submit.isPending} onClick={() => submit.mutate()}>Submit</Button>
          </div>
        </Card>
        <Card title="History">
          <DataTable rows={q.data} loading={q.isLoading} empty="No identity checks yet." columns={[
            { key: "created_at", header: "Submitted", render: (r) => d(r.created_at) },
            { key: "id_type", header: "Type", render: (r) => label(r.id_type) },
            { key: "id_number_masked", header: "Number", render: (r) => <code>{r.id_number_masked}</code> },
            { key: "status", header: "Status", render: (r) => <span><StatusPill status={r.status} /> {r.is_demo && <DemoBadge />}</span> },
            { key: "expires_at", header: "Expires", render: (r) => d(r.expires_at) },
            { key: "rejection_reason", header: "Reason", render: (r) => r.rejection_reason || "—" },
          ]} />
        </Card>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- matters
export function PortalMatters() {
  const q = useList("/portal/matters");
  return (
    <div>
      <PageHeader title="My matters" />
      <div className="space-y-3">
        {(q.data ?? []).map((m) => (
          <Card key={m.id} title={<span><span className="font-mono">{m.matter_number}</span> · {m.title}</span>} actions={<StatusPill status={m.status} />}>
            <KV items={[["Category", label(m.category)], ["Responsible lawyer", m.responsible_lawyer_name ?? "—"], ["Opened", d(m.opened_at)], ["Closed", d(m.closed_at)]]} />
            {m.description && <p className="mt-3 text-sm text-slate-600">{m.description}</p>}
            {(m.deadlines ?? []).length > 0 && (
              <ul className="mt-3 text-sm">{m.deadlines.map((x: Row, i: number) => <li key={i}>📌 {x.title} — {dt(x.due_at)} <StatusPill status={x.status} /></li>)}</ul>
            )}
          </Card>
        ))}
        {!q.isLoading && (q.data ?? []).length === 0 && <Card><p className="text-sm text-slate-500">No matters yet.</p></Card>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- documents
export function PortalDocuments() {
  const docs = useList("/portal/documents");
  const reqs = useList("/portal/document-requests");
  const [uploading, setUploading] = useState(false);
  const [fulfil, setFulfil] = useState<Row | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const doFulfil = useAction(() => upload(`/portal/document-requests/${fulfil!.id}/fulfil`, { file }), {
    success: "Thank you — document received", onSuccess: () => { setFulfil(null); setFile(null); },
  });
  return (
    <div>
      <PageHeader title="Documents" actions={<Button icon={<Upload className="h-4 w-4" />} onClick={() => setUploading(true)}>Upload a document</Button>} />
      <div className="space-y-4">
        <Card title="Requested uploads">
          <DataTable rows={reqs.data} loading={reqs.isLoading} empty="No requests from the office." columns={[
            { key: "title", header: "Requested document", render: (r) => <span><b>{r.title}</b><span className="block text-xs text-slate-500">{r.description}</span></span> },
            { key: "due_date", header: "Due", render: (r) => d(r.due_date) },
            { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
            { key: "a", header: "", render: (r) => r.status === "requested" && <Button size="sm" onClick={() => setFulfil(r)}>Upload</Button> },
          ]} />
        </Card>
        <Card title="My files & results">
          <DataTable rows={docs.data} loading={docs.isLoading} searchKeys={(r) => `${r.title} ${r.category}`} empty="No documents shared with you yet." columns={[
            { key: "title", header: "Title", render: (r) => <b>{r.title}</b> },
            { key: "category", header: "Category", render: (r) => label(r.category) },
            { key: "updated_at", header: "Updated", render: (r) => dt(r.updated_at) },
            { key: "a", header: "", render: (r) => <DocButtons doc={r} portal /> },
          ]} />
        </Card>
      </div>
      <UploadDialog open={uploading} onClose={() => setUploading(false)} path="/portal/documents/upload" allowVisibility={false} defaultCategory="supporting" />
      <Modal open={!!fulfil} onClose={() => setFulfil(null)} title={`Upload: ${fulfil?.title ?? ""}`} footer={
        <><Button variant="secondary" onClick={() => setFulfil(null)}>Cancel</Button><Button disabled={!file} loading={doFulfil.isPending} onClick={() => doFulfil.mutate()}>Upload</Button></>
      }>
        <FileUpload file={file} onFile={setFile} />
      </Modal>
    </div>
  );
}

// ---------------------------------------------------------------- invoices
export function PortalInvoices() {
  const q = useList("/portal/invoices");
  const [paying, setPaying] = useState<Row | null>(null);
  const [method, setMethod] = useState("card_demo");
  const pay = useAction(() => post(`/portal/invoices/${paying!.id}/pay`, { method }), {
    success: (r) => `Paid in TEST MODE — receipt ${r.receipt_number}`, onSuccess: () => setPaying(null),
  });
  const receipt = (docId: number) => openDocument(`/portal/documents/${docId}/download-url`, "inline").catch((e) => toast.error(toApiError(e).message));
  return (
    <div>
      <PageHeader title="Invoices" subtitle={<span className="inline-flex items-center gap-2">Payments run in test mode — no money moves <DemoBadge kind="TEST MODE" /></span>} />
      <div className="space-y-3">
        {(q.data ?? []).map((inv) => (
          <Card key={inv.id} title={<span className="font-mono">{inv.invoice_number}</span>} actions={<><StatusPill status={inv.status} />
            {["issued", "partially_paid"].includes(inv.status) && <Button size="sm" icon={<CreditCard className="h-3.5 w-3.5" />} onClick={() => setPaying(inv)}>Pay (TEST MODE)</Button>}</>}>
            <table className="w-full text-sm">
              <tbody>
                {inv.lines.map((l: Row) => <tr key={l.id}><td className="py-0.5">{l.description}</td><td className="text-right text-slate-500">{l.quantity} × {money(l.unit_price)}{Number(l.discount_percent) ? ` −${l.discount_percent}%` : ""}{Number(l.tax_rate) ? ` +${l.tax_rate}% tax` : ""}</td><td className="w-28 text-right">{money(l.line_total)}</td></tr>)}
              </tbody>
            </table>
            <div className="mt-2 flex flex-wrap justify-between gap-2 border-t pt-2 text-sm">
              <span>Due {d(inv.due_date)}</span>
              <span>Total <b>{money(inv.total, inv.currency)}</b> · Paid {money(inv.amount_paid, inv.currency)} · Balance <b>{money(inv.balance_due, inv.currency)}</b></span>
            </div>
            {inv.payments.length > 0 && (
              <ul className="mt-2 space-y-1 text-xs text-slate-600">
                {inv.payments.map((p: Row) => (
                  <li key={p.id} className="flex flex-wrap items-center gap-2">
                    {label(p.kind)} {money(p.amount)} · {label(p.method)} · {p.receipt_number} {p.is_test_mode && <DemoBadge kind="TEST MODE" />}
                    {p.receipt_document && <Button size="sm" variant="ghost" icon={<FileDown className="h-3.5 w-3.5" />} onClick={() => receipt(p.receipt_document)}>Receipt</Button>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        ))}
        {!q.isLoading && (q.data ?? []).length === 0 && <Card><p className="text-sm text-slate-500">No invoices.</p></Card>}
      </div>
      <Modal open={!!paying} onClose={() => setPaying(null)} title={`Pay ${paying?.invoice_number ?? ""}`} footer={
        <><Button variant="secondary" onClick={() => setPaying(null)}>Cancel</Button><Button loading={pay.isPending} onClick={() => pay.mutate()}>Pay {paying && money(paying.balance_due, paying.currency)} (TEST)</Button></>
      }>
        <p className="mb-3 text-sm text-amber-800"><DemoBadge kind="TEST MODE" /> This is a demo payment adapter. No card is charged.</p>
        <Select label="Method" value={method} onChange={(e) => setMethod(e.target.value)}
          options={[{ value: "card_demo", label: "Card (demo)" }, { value: "mobile_money_demo", label: "Mobile money (demo)" }]} />
      </Modal>
    </div>
  );
}

// ---------------------------------------------------------------- messages
export function PortalMessages() {
  const q = useList("/portal/messages");
  const [body, setBody] = useState("");
  const send = useAction(() => post("/portal/messages", { body }), { success: "Message sent", onSuccess: () => setBody("") });
  return (
    <div>
      <PageHeader title="Secure messages" subtitle="Messages with your notary and legal team." />
      <Card>
        <ul className="mb-4 max-h-[30rem] space-y-2 overflow-y-auto">
          {(q.data ?? []).map((m) => (
            <li key={m.id} className={`max-w-[85%] rounded-lg p-3 text-sm ${m.from_me ? "ml-auto bg-brand-dark text-white" : "bg-slate-100"}`}>
              <p className={`text-xs ${m.from_me ? "text-sky-100" : "text-slate-500"}`}>{m.from_me ? "You" : m.sender_name} · {dt(m.created_at)}</p>
              <p className="mt-1 whitespace-pre-line">{m.body}</p>
            </li>
          ))}
          {!q.isLoading && (q.data ?? []).length === 0 && <li className="text-sm text-slate-500">No messages yet.</li>}
        </ul>
        <Textarea label="New message" value={body} onChange={(e) => setBody(e.target.value)} />
        <Button className="mt-2" icon={<Send className="h-4 w-4" />} disabled={!body.trim()} loading={send.isPending} onClick={() => send.mutate()}>Send</Button>
      </Card>
    </div>
  );
}
