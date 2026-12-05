import { useMemo, useState } from "react";
import { CheckCircle2, FilePlus2, FlaskConical, Play, ShieldCheck, ShieldX, Stamp, Upload } from "lucide-react";
import { format } from "date-fns";
import { openDocument, patch, post, toApiError, type ApiError, type Row } from "../../lib/api";
import { useAction, useList, useOne } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { dt, label } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, KV, PageHeader, Select, Spinner, Textarea } from "../../components/ui";
import { ConfirmDialog, Drawer, Modal, Tabs } from "../../components/overlays";
import { BlockedActionAlert, Chip, DemoBadge, LiveIndicator } from "../../components/misc";
import { AppointmentActions, DocButtons, UploadDialog, useStaff, DOC_CATEGORIES } from "../../components/domain";
import { toast } from "sonner";

export function NotaryWorkbench() {
  const { user } = useAuth();
  const isAssistant = user?.role === "assistant";
  const [tab, setTab] = useState("appointments");
  const tabs = [
    { id: "appointments", label: "Appointments" },
    { id: "identity", label: "ID checks" },
    ...(isAssistant ? [] : [{ id: "acts", label: "Notarial acts" }, { id: "journal", label: "Act journal" }]),
    { id: "documents", label: "Document review" },
  ];
  return (
    <div>
      <PageHeader title={isAssistant ? "Appointments & identity" : "Notary workbench"}
        subtitle="Pending requests, identity checks, notarial acts and the append-only journal."
        actions={<LiveIndicator prefixes={["/appointments", "/identity-checks", "/notarial-acts", "/journal-entries", "/documents"]} />} />
      <Tabs tabs={tabs} active={tab} onChange={setTab} />
      {tab === "appointments" && <AppointmentsTab />}
      {tab === "identity" && <IdentityTab canReview={!isAssistant} />}
      {tab === "acts" && <ActsTab />}
      {tab === "journal" && <JournalTab />}
      {tab === "documents" && <DocumentsTab />}
    </div>
  );
}

// ---------------------------------------------------------------- appointments
function AppointmentsTab() {
  const [scope, setScope] = useState<"today" | "pending" | "upcoming">("pending");
  const today = format(new Date(), "yyyy-MM-dd");
  const params = scope === "today" ? { start_at__date: today }
    : scope === "pending" ? { status__in: "requested,returned_for_evidence" }
      : { status__in: "confirmed,rescheduled", start_at__gte: new Date().toISOString() };
  const q = useList("/appointments", params);
  const notaries = useStaff("notary");
  return (
    <Card>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error}
        searchKeys={(r) => `${r.client_name} ${r.service_name} ${r.notary_name ?? ""} ${r.status}`}
        toolbar={
          <div className="flex gap-1" role="group" aria-label="Filter">
            {(["today", "pending", "upcoming"] as const).map((s) => (
              <Button key={s} size="sm" variant={scope === s ? "primary" : "secondary"} onClick={() => setScope(s)}>{label(s)}</Button>
            ))}
          </div>
        }
        empty="No appointments in this view."
        columns={[
          { key: "start_at", header: "When", render: (r) => dt(r.start_at), sortValue: (r) => r.start_at },
          { key: "client_name", header: "Client" },
          { key: "service_name", header: "Service" },
          { key: "notary_name", header: "Notary", render: (r) => r.notary_name ?? <span className="text-slate-500">unassigned</span> },
          { key: "mode", header: "Mode", render: (r) => <span>{label(r.mode)} {r.mode === "remote_demo" && <DemoBadge />}</span>, hideOnMobile: true },
          { key: "status", header: "Status", render: (r) => <span title={r.status_reason}><StatusPill status={r.status} /></span> },
          { key: "fee", header: "Fee", render: (r) => (r.fee ? `$${r.fee}` : "—"), hideOnMobile: true },
          { key: "actions", header: "Actions", render: (r) => <AppointmentActions appt={r} notaries={notaries.data ?? []} compact /> },
        ]} />
    </Card>
  );
}

// ---------------------------------------------------------------- identity
function IdentityTab({ canReview }: { canReview: boolean }) {
  const [status, setStatus] = useState("pending");
  const q = useList("/identity-checks", status ? { status } : {});
  const [rejecting, setRejecting] = useState<Row | null>(null);
  const review = useAction((a: { id: number; decision: string; rejection_reason?: string }) =>
    post(`/identity-checks/${a.id}/review`, a), {
    success: (r) => `Identity check ${r.status}${r.is_demo ? " (DEMO simulation)" : ""}`,
    onSuccess: () => setRejecting(null),
  });
  return (
    <Card>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error}
        searchKeys={(r) => `${r.client_name} ${r.id_number_masked} ${r.status}`}
        toolbar={<Select aria-label="Status filter" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses"
          options={["pending", "verified", "rejected", "expired"].map((s) => ({ value: s, label: label(s) }))} />}
        empty="No identity checks in this view."
        columns={[
          { key: "client_name", header: "Client" },
          { key: "id_type", header: "ID type", render: (r) => label(r.id_type) },
          { key: "id_number_masked", header: "Number", render: (r) => <code>{r.id_number_masked}</code> },
          { key: "status", header: "Status", render: (r) => <span className="inline-flex gap-1"><StatusPill status={r.status} />{r.is_demo && <DemoBadge />}</span> },
          { key: "created_at", header: "Submitted", render: (r) => dt(r.created_at), hideOnMobile: true },
          { key: "reviewer_name", header: "Reviewed", render: (r) => (r.reviewed_at ? `${r.reviewer_name ?? ""} · ${dt(r.reviewed_at)}` : "—"), hideOnMobile: true },
          { key: "expires_at", header: "Expires", render: (r) => dt(r.expires_at), hideOnMobile: true },
          { key: "actions", header: "Actions", render: (r) => (
            <div className="flex flex-wrap gap-1">
              {r.evidence_document && <Button size="sm" variant="secondary" onClick={() => openDocument(`/documents/${r.evidence_document}/download-url`, "inline").catch((e) => toast.error(toApiError(e).message))}>Preview evidence</Button>}
              {canReview && r.status === "pending" && (
                <>
                  <Button size="sm" variant="success" icon={<ShieldCheck className="h-3.5 w-3.5" />} loading={review.isPending}
                    onClick={() => review.mutate({ id: r.id, decision: "verify" })}>Verify</Button>
                  <Button size="sm" variant="secondary" icon={<ShieldX className="h-3.5 w-3.5" />} onClick={() => setRejecting(r)}>Reject</Button>
                  <Button size="sm" variant="ghost" icon={<FlaskConical className="h-3.5 w-3.5" />} onClick={() => review.mutate({ id: r.id, decision: "simulate" })}>Simulate (DEMO)</Button>
                </>
              )}
              {r.status === "rejected" && <span className="text-xs text-red-700">{r.rejection_reason}</span>}
            </div>
          ) },
        ]} />
      <ConfirmDialog open={!!rejecting} onClose={() => setRejecting(null)} title="Reject identity check" danger reason="required"
        confirmLabel="Reject" loading={review.isPending} message={`Client: ${rejecting?.client_name}`}
        onConfirm={(reason) => rejecting && review.mutate({ id: rejecting.id, decision: "reject", rejection_reason: reason })} />
    </Card>
  );
}

// ---------------------------------------------------------------- acts
function ActsTab() {
  const [status, setStatus] = useState("");
  const q = useList("/notarial-acts", status ? { status } : {});
  const [openId, setOpenId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  return (
    <Card actions={<Button icon={<FilePlus2 className="h-4 w-4" />} onClick={() => setCreating(true)}>New act</Button>}>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error} onRowClick={(r) => setOpenId(r.id)}
        searchKeys={(r) => `${r.client_name} ${r.act_type} ${r.status} ${(r.journal_references ?? []).join(" ")}`}
        toolbar={<Select aria-label="Status filter" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses"
          options={["draft", "in_progress", "completed", "cancelled"].map((s) => ({ value: s, label: label(s) }))} />}
        columns={[
          { key: "id", header: "#", render: (r) => `#${r.id}` },
          { key: "client_name", header: "Client" },
          { key: "act_type", header: "Act", render: (r) => label(r.act_type) },
          { key: "notary_name", header: "Notary", hideOnMobile: true },
          { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
          { key: "journal_references", header: "Journal", render: (r) => (r.journal_references ?? []).map((j: string) => <Chip key={j} className="mr-1 font-mono">{j}</Chip>) },
          { key: "completed_at", header: "Completed", render: (r) => dt(r.completed_at), hideOnMobile: true },
        ]} />
      {openId && <ActDrawer id={openId} onClose={() => setOpenId(null)} />}
      {creating && <CreateActModal onClose={() => setCreating(false)} onCreated={(id) => { setCreating(false); setOpenId(id); }} />}
    </Card>
  );
}

function CreateActModal({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const appts = useList("/appointments", { status__in: "confirmed,rescheduled" });
  const [appointment, setAppointment] = useState("");
  const [actType, setActType] = useState("affidavit");
  const [location, setLocation] = useState("");
  const [party, setParty] = useState("");
  const chosen = appts.data?.find((a) => String(a.id) === appointment);
  const m = useAction(() => post("/notarial-acts", {
    appointment: Number(appointment), act_type: actType, location,
    parties: [{ name: party || chosen?.client_name, role: "signer" }],
  }), { success: "Act created", onSuccess: (r) => onCreated(r.id) });
  return (
    <Modal open onClose={onClose} title="New notarial act" footer={
      <><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!appointment} loading={m.isPending} onClick={() => m.mutate()}>Create</Button></>
    }>
      <div className="space-y-3">
        <Select label="Confirmed appointment" value={appointment} onChange={(e) => setAppointment(e.target.value)} placeholder="Select…"
          options={(appts.data ?? []).map((a) => ({ value: a.id, label: `${dt(a.start_at)} · ${a.client_name} · ${a.service_name}` }))} />
        <Select label="Act type" value={actType} onChange={(e) => setActType(e.target.value)}
          options={["affidavit", "acknowledgment", "certified_copy", "witnessing", "other"].map((v) => ({ value: v, label: label(v) }))} />
        <Input label="Location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Defaults to the office" />
        <Input label="Signer / party name" value={party} onChange={(e) => setParty(e.target.value)} placeholder={chosen?.client_name} />
      </div>
    </Modal>
  );
}

function ActDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useOne(`/notarial-acts/${id}`);
  const act = q.data;
  const docs = useList(act ? "/documents" : null, act ? { client: act.client } : {});
  const [blocked, setBlocked] = useState<ApiError | null>(null);
  const [success, setSuccess] = useState<Row | null>(null);
  const [uploading, setUploading] = useState(false);
  const [attach, setAttach] = useState("");
  const [correcting, setCorrecting] = useState(false);
  const evidenceIds: number[] = useMemo(() => act?.evidence ?? [], [act?.evidence]);
  const evidence = useMemo(() => (docs.data ?? []).filter((d) => evidenceIds.includes(d.id)), [docs.data, evidenceIds]);
  const attachable = (docs.data ?? []).filter((d) => !evidenceIds.includes(d.id));

  const complete = useAction(() => post(`/notarial-acts/${id}/complete`), {
    onSuccess: (r) => { setBlocked(null); setSuccess(r); toast.success(`Act completed — ${r.journal_entry?.reference}`); },
  });
  const start = useAction(() => post(`/notarial-acts/${id}/start`), { success: "Act started" });
  const addEvidence = useAction(() => patch(`/notarial-acts/${id}`, { evidence: [...evidenceIds, Number(attach)] }), {
    success: "Evidence attached", onSuccess: () => setAttach(""),
  });

  return (
    <Drawer open onClose={onClose} title={`Notarial act #${id}`}>
      {!act ? <Spinner /> : (
        <div className="space-y-4">
          <BlockedActionAlert error={blocked} onDismiss={() => setBlocked(null)} />
          {success && (
            <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-900" role="status">
              <p className="flex items-center gap-2 font-semibold"><CheckCircle2 className="h-5 w-5" /> Act completed and recorded in the journal</p>
              <p className="mt-1">Journal reference <span className="font-mono text-base font-bold">{success.journal_entry?.reference}</span></p>
              <p className="mt-1 flex items-center gap-2">Signature: demo e-signature <DemoBadge title="Demo e-signature — not legally compliant" /> <span className="text-xs">legally_compliant = false</span></p>
            </div>
          )}
          <KV items={[
            ["Client", act.client_name], ["Notary", act.notary_name], ["Act type", label(act.act_type)],
            ["Status", <StatusPill status={act.status} />], ["Location", act.location], ["Mode", label(act.mode)],
            ["Parties", (act.parties ?? []).map((p: Row) => `${p.name} (${p.role})`).join(", ")],
            ["Journal", (act.journal_references ?? []).join(", ") || "—"],
          ]} />
          <section>
            <h3 className="mb-2 text-sm font-semibold">Evidence</h3>
            {evidence.length === 0 ? <p className="text-sm text-slate-500">No evidence attached.</p> : (
              <ul className="divide-y rounded-lg border">
                {evidence.map((d) => (
                  <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
                    <span><b>{d.title}</b> <Chip>{label(d.category)}</Chip></span>
                    <DocButtons doc={d} />
                  </li>
                ))}
              </ul>
            )}
            {act.status !== "completed" && act.status !== "cancelled" && (
              <div className="mt-2 flex flex-wrap items-end gap-2">
                <div className="min-w-0 flex-1">
                  <Select label="Attach an existing client document" value={attach} onChange={(e) => setAttach(e.target.value)} placeholder="Select…"
                    options={attachable.map((d) => ({ value: d.id, label: `${d.title} (${label(d.category)})` }))} />
                </div>
                <Button variant="secondary" disabled={!attach} loading={addEvidence.isPending} onClick={() => addEvidence.mutate()}>Attach</Button>
                <Button variant="secondary" icon={<Upload className="h-4 w-4" />} onClick={() => setUploading(true)}>Upload new evidence</Button>
              </div>
            )}
          </section>
          <div className="flex flex-wrap gap-2 border-t pt-4">
            {act.status === "draft" && <Button variant="secondary" icon={<Play className="h-4 w-4" />} loading={start.isPending} onClick={() => start.mutate()}>Start act</Button>}
            {(act.status === "draft" || act.status === "in_progress") && (
              <Button variant="success" icon={<Stamp className="h-4 w-4" />} loading={complete.isPending}
                onClick={() => complete.mutate(undefined, { onError: (e) => { if (e.status === 409) setBlocked(e); } })}>Complete act</Button>
            )}
            {act.status === "completed" && <Button variant="secondary" onClick={() => setCorrecting(true)}>Record correction</Button>}
          </div>
          <UploadDialog open={uploading} onClose={() => setUploading(false)} title="Upload evidence for this act"
            fixed={{ act: id }} defaultCategory="original_document" />
          {correcting && <CorrectionModal actId={id} onClose={() => setCorrecting(false)} />}
        </div>
      )}
    </Drawer>
  );
}

function CorrectionModal({ actId, onClose }: { actId: number; onClose: () => void }) {
  const [field, setField] = useState("location");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const m = useAction(() => post(`/notarial-acts/${actId}/corrections`, { reason, changes: { [field]: value } }), {
    success: (r) => `Correction recorded as ${r.reference}`, onSuccess: onClose,
  });
  return (
    <Modal open onClose={onClose} title="Record journal correction" footer={
      <><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!reason.trim() || !value} loading={m.isPending} onClick={() => m.mutate()}>Record correction</Button></>
    }>
      <p className="mb-3 text-sm text-slate-600">The original entry is never changed: a new correction entry supersedes it.</p>
      <div className="space-y-3">
        <Select label="Field" value={field} onChange={(e) => setField(e.target.value)} options={["location", "outcome", "mode"].map((f) => ({ value: f, label: label(f) }))} />
        <Input label="Corrected value" value={value} onChange={(e) => setValue(e.target.value)} />
        <Textarea label="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} />
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------- journal
function JournalTab() {
  const q = useList("/journal-entries");
  const [show, setShow] = useState<Row | null>(null);
  return (
    <Card title={<span className="flex items-center gap-2">Act journal <span className="text-xs font-normal text-slate-500">append-only · read-only</span></span>}>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error} onRowClick={setShow}
        searchKeys={(r) => `${r.reference} ${r.act_type} ${r.recorded_by_name} ${r.entry_type}`}
        columns={[
          { key: "reference", header: "Reference", render: (r) => <span className="font-mono font-semibold">{r.reference}</span>, sortValue: (r) => r.sequence_number },
          { key: "entry_type", header: "Type", render: (r) => <StatusPill status={r.entry_type} /> },
          { key: "supersedes_reference", header: "Supersedes", render: (r) => (r.supersedes_reference ? <span className="font-mono">↳ {r.supersedes_reference}</span> : "—") },
          { key: "act_type", header: "Act", render: (r) => `${label(r.act_type)} #${r.act}` },
          { key: "client", header: "Client", render: (r) => r.snapshot?.client?.name ?? "—", hideOnMobile: true },
          { key: "recorded_by_name", header: "Notary", hideOnMobile: true },
          { key: "recorded_at", header: "Recorded", render: (r) => dt(r.recorded_at), sortValue: (r) => r.recorded_at },
        ]} />
      {show && (
        <Modal open onClose={() => setShow(null)} title={`Journal entry ${show.reference}`} wide>
          <KV items={[
            ["Type", <StatusPill status={show.entry_type} />], ["Supersedes", show.supersedes_reference ?? "—"],
            ["Recorded by", show.recorded_by_name], ["Recorded at", dt(show.recorded_at)],
            ["Correction reason", show.correction_reason || "—"],
          ]} />
          <h3 className="mb-1 mt-4 text-sm font-semibold">Frozen snapshot</h3>
          <pre className="max-h-96 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">{JSON.stringify(show.snapshot, null, 2)}</pre>
        </Modal>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- documents
function DocumentsTab() {
  const [category, setCategory] = useState("");
  const q = useList("/documents", category ? { category } : {});
  return (
    <Card>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error}
        searchKeys={(r) => `${r.title} ${(r.tags ?? []).join(" ")} ${r.folder} ${r.category}`}
        toolbar={<Select aria-label="Category filter" className="w-52" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="All categories" options={DOC_CATEGORIES} />}
        columns={[
          { key: "title", header: "Title", render: (r) => <span className="font-medium">{r.title} {r.is_sensitive && <Chip className="bg-red-50 text-red-700">sensitive</Chip>}</span> },
          { key: "category", header: "Category", render: (r) => label(r.category) },
          { key: "tags", header: "Tags", render: (r) => (r.tags ?? []).map((t: string) => <Chip key={t} className="mr-1">{t}</Chip>), hideOnMobile: true },
          { key: "visibility", header: "Visibility", render: (r) => label(r.visibility), hideOnMobile: true },
          { key: "updated_at", header: "Updated", render: (r) => dt(r.updated_at), sortValue: (r) => r.updated_at },
          { key: "actions", header: "", render: (r) => <DocButtons doc={r} /> },
        ]} />
    </Card>
  );
}
