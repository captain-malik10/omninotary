import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Archive, CheckCircle2, FolderOpen, Lock, MessageSquare, Plus, Search, Send, Upload, XCircle } from "lucide-react";
import { patch, post, type ApiError, type Row } from "../../lib/api";
import { useAction, useList, useOne } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { d, dt, label, money } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, KV, PageHeader, Select, Spinner, Textarea } from "../../components/ui";
import { ConfirmDialog, Modal, Tabs } from "../../components/overlays";
import { BlockedActionAlert, Chip, LiveIndicator } from "../../components/misc";
import { DocButtons, UploadDialog, useStaff } from "../../components/domain";

const CATEGORIES = ["corporate", "litigation", "property", "family", "employment", "probate", "immigration", "other"];

export function MattersList() {
  const navigate = useNavigate();
  const [status, setStatus] = useState("");
  const q = useList("/matters", status ? { status } : {});
  const [creating, setCreating] = useState(false);
  return (
    <div>
      <PageHeader title="Lawyer workbench" subtitle="Matters, deadlines, tasks and document folders."
        actions={<>
          <LiveIndicator prefixes={["/matters", "/tasks", "/deadlines", "/approvals"]} />
          <Link to="/lawyer/reviews"><Button variant="secondary">My reviews &amp; approvals</Button></Link>
          <Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>New matter</Button>
        </>} />
      <UpcomingStrip />
      <Card>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} onRowClick={(r) => navigate(`/matters/${r.id}`)}
          searchKeys={(r) => `${r.matter_number} ${r.title} ${r.client_name} ${r.responsible_lawyer_name ?? ""}`}
          toolbar={<Select aria-label="Status filter" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses"
            options={["intake", "conflict_check", "open", "in_review", "closed", "archived"].map((s) => ({ value: s, label: label(s) }))} />}
          columns={[
            { key: "matter_number", header: "Number", render: (r) => <span className="font-mono font-semibold">{r.matter_number}</span> },
            { key: "title", header: "Title", render: (r) => <span>{r.title} {r.is_sensitive && <Lock className="inline h-3.5 w-3.5 text-red-600" aria-label="sensitive" />}</span> },
            { key: "client_name", header: "Client" },
            { key: "category", header: "Category", render: (r) => label(r.category), hideOnMobile: true },
            { key: "responsible_lawyer_name", header: "Lawyer", render: (r) => r.responsible_lawyer_name ?? "—", hideOnMobile: true },
            { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
            { key: "tasks", header: "Tasks done", render: (r) => { const c = r.task_counts ?? {}; const total = Object.values(c).reduce((a: number, b) => a + Number(b), 0); return `${c.done ?? 0}/${total}`; }, hideOnMobile: true },
          ]} />
      </Card>
      {creating && <NewMatterModal onClose={() => setCreating(false)} onCreated={(id) => navigate(`/matters/${id}`)} />}
    </div>
  );
}

function UpcomingStrip() {
  const deadlines = useList("/deadlines", { status: "pending" });
  const overdueTasks = useList("/tasks", { overdue: 1 });
  const now = Date.now();
  const soon = (deadlines.data ?? []).filter((x) => new Date(x.due_at).getTime() < now + 14 * 864e5).slice(0, 6);
  return (
    <div className="mb-4 grid gap-4 md:grid-cols-2">
      <Card title="Deadlines (next 14 days & overdue)">
        {soon.length === 0 ? <p className="text-sm text-slate-500">No upcoming deadlines.</p> : (
          <ul className="space-y-1 text-sm">
            {soon.map((x) => {
              const overdue = new Date(x.due_at).getTime() < now;
              return (
                <li key={x.id} className="flex justify-between gap-2">
                  <Link to={`/matters/${x.matter}`} className="hover:underline"><span className="font-mono text-xs">{x.matter_number}</span> {x.title}</Link>
                  <span className={overdue ? "font-semibold text-red-700" : "text-slate-600"}>{overdue ? "OVERDUE · " : ""}{dt(x.due_at)}</span>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      <Card title="Overdue tasks">
        {(overdueTasks.data ?? []).length === 0 ? <p className="text-sm text-slate-500">Nothing overdue.</p> : (
          <ul className="space-y-1 text-sm">
            {(overdueTasks.data ?? []).slice(0, 6).map((t) => (
              <li key={t.id} className="flex justify-between gap-2">
                <Link to={`/matters/${t.matter}`} className="hover:underline">{t.title}</Link>
                <span className="text-red-700">{d(t.due_date)} · {t.assignee_name ?? "unassigned"}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function NewMatterModal({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const clients = useList("/clients");
  const [f, setF] = useState({ title: "", category: "corporate", client: "", description: "", is_sensitive: false });
  const m = useAction(() => post("/matters", { ...f, client: Number(f.client) }), {
    success: (r) => `Matter ${r.matter_number} created`, onSuccess: (r) => onCreated(r.id),
  });
  return (
    <Modal open onClose={onClose} title="New matter (intake)" footer={
      <><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!f.title || !f.client} loading={m.isPending} onClick={() => m.mutate()}>Create</Button></>
    }>
      <div className="space-y-3">
        <Input label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <Select label="Client" value={f.client} onChange={(e) => setF({ ...f, client: e.target.value })} placeholder="Select…"
          options={(clients.data ?? []).map((c) => ({ value: c.id, label: c.display_name }))} />
        <Select label="Category" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} options={CATEGORIES.map((c) => ({ value: c, label: label(c) }))} />
        <Textarea label="Description" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_sensitive} onChange={(e) => setF({ ...f, is_sensitive: e.target.checked })} /> Sensitive matter (files restricted to the team)</label>
      </div>
    </Modal>
  );
}

// ================================================================= detail
export function MatterDetail() {
  const { id } = useParams();
  const q = useOne(`/matters/${id}`);
  const [tab, setTab] = useState("overview");
  const m = q.data;
  if (q.isError) return <NotFound what="Matter" back="/lawyer" />;
  if (q.isLoading || !m) return <Spinner />;
  return (
    <div>
      <PageHeader title={`${m.matter_number} · ${m.title}`} subtitle={<span className="inline-flex flex-wrap items-center gap-2">
        <StatusPill status={m.status} /> {m.client_name} · {label(m.category)} {m.is_sensitive && <Chip className="bg-red-50 text-red-700">sensitive</Chip>}</span>}
        actions={<Link to="/lawyer"><Button variant="secondary">All matters</Button></Link>} />
      <Tabs active={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview" }, { id: "parties", label: "Parties" }, { id: "conflicts", label: "Conflict check" },
        { id: "tasks", label: "Tasks" }, { id: "deadlines", label: "Deadlines" }, { id: "documents", label: "Documents" },
        { id: "approvals", label: "Approvals" }, { id: "messages", label: "Messages" }, { id: "invoices", label: "Invoices" },
      ]} />
      {tab === "overview" && <Overview m={m} />}
      {tab === "parties" && <Parties m={m} />}
      {tab === "conflicts" && <Conflicts m={m} />}
      {tab === "tasks" && <Tasks m={m} />}
      {tab === "deadlines" && <Deadlines m={m} />}
      {tab === "documents" && <MatterDocuments m={m} />}
      {tab === "approvals" && <Approvals m={m} />}
      {tab === "messages" && <Messages m={m} />}
      {tab === "invoices" && <MatterInvoices m={m} />}
    </div>
  );
}

function Overview({ m }: { m: Row }) {
  const lawyers = useStaff("lawyer");
  const [blocked, setBlocked] = useState<ApiError | null>(null);
  const [closing, setClosing] = useState(false);
  const [lawyer, setLawyer] = useState(String(m.responsible_lawyer ?? ""));
  const onErr = { onError: (e: ApiError) => { if (e.status === 409) setBlocked(e); } };
  const useMatterAction = (path: string, body?: unknown, success?: string) => useAction(() => post(`/matters/${m.id}/${path}`, body), {
    success, onSuccess: () => setBlocked(null),
  });
  const conflict = useMatterAction("conflict-check", {}, "Conflict check completed");
  const open = useMatterAction("open", undefined, "Matter opened");
  const review = useMatterAction("submit-review", undefined, "Matter submitted for review");
  const archive = useMatterAction("archive", undefined, "Matter archived");
  const assign = useAction(() => post(`/matters/${m.id}/assign-lawyer`, { lawyer: Number(lawyer) }), { success: "Responsible lawyer assigned" });
  const close = useAction((notes: string) => post(`/matters/${m.id}/close`, { closure_notes: notes }), {
    success: "Matter closed", onSuccess: () => { setClosing(false); setBlocked(null); },
  });
  const cc = m.latest_conflict_check;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2 space-y-4">
        <BlockedActionAlert error={blocked} onDismiss={() => setBlocked(null)} />
        <Card title="Matter">
          <KV items={[
            ["Matter number", <span className="font-mono">{m.matter_number}</span>], ["Status", <StatusPill status={m.status} />],
            ["Client", m.client_name], ["Responsible lawyer", m.responsible_lawyer_name ?? "—"],
            ["Opened", dt(m.opened_at)], ["Closed", dt(m.closed_at)],
            ["Latest conflict check", cc ? <span><StatusPill status={cc.status} /> {cc.hits} hit(s) · {dt(cc.created_at)}</span> : "none"],
            ["Tasks", Object.entries(m.task_counts ?? {}).map(([k, v]) => `${label(k)}: ${v}`).join(" · ")],
          ]} />
          {m.description && <p className="mt-4 whitespace-pre-line text-sm text-slate-700">{m.description}</p>}
          {m.closure_notes && <p className="mt-2 text-sm"><b>Closure notes:</b> {m.closure_notes}</p>}
        </Card>
      </div>
      <Card title="Workflow">
        <ol className="mb-4 space-y-1 text-xs text-slate-500">
          {["intake", "conflict_check", "open", "in_review", "closed", "archived"].map((s) => (
            <li key={s} className={s === m.status ? "font-semibold text-brand-dark" : ""}>{s === m.status ? "▶ " : "· "}{label(s)}</li>
          ))}
        </ol>
        <div className="flex flex-col gap-2">
          {["intake", "conflict_check", "open"].includes(m.status) && (
            <Button variant="secondary" icon={<Search className="h-4 w-4" />} loading={conflict.isPending} onClick={() => conflict.mutate()}>Run conflict check</Button>
          )}
          {!["closed", "archived"].includes(m.status) && (
            <div className="flex items-end gap-2">
              <div className="flex-1"><Select label="Responsible lawyer" value={lawyer} onChange={(e) => setLawyer(e.target.value)} placeholder="Select…"
                options={(lawyers.data ?? []).map((u) => ({ value: u.id, label: u.full_name }))} /></div>
              <Button variant="secondary" disabled={!lawyer} loading={assign.isPending} onClick={() => assign.mutate()}>Assign</Button>
            </div>
          )}
          {["intake", "conflict_check"].includes(m.status) && <Button icon={<FolderOpen className="h-4 w-4" />} loading={open.isPending} onClick={() => open.mutate(undefined, onErr)}>Open matter</Button>}
          {m.status === "open" && <Button variant="secondary" loading={review.isPending} onClick={() => review.mutate(undefined, onErr)}>Submit for review</Button>}
          {["open", "in_review"].includes(m.status) && <Button variant="success" icon={<CheckCircle2 className="h-4 w-4" />} onClick={() => setClosing(true)}>Close matter</Button>}
          {m.status === "closed" && <Button variant="secondary" icon={<Archive className="h-4 w-4" />} loading={archive.isPending} onClick={() => archive.mutate(undefined, onErr)}>Archive</Button>}
        </div>
      </Card>
      <ConfirmDialog open={closing} onClose={() => setClosing(false)} title={`Close ${m.matter_number}`} reason="optional"
        confirmLabel="Close matter" loading={close.isPending} message="All tasks must be done and all approvals approved."
        onConfirm={(notes) => close.mutate(notes, { onError: (e) => { if (e.status === 409) { setBlocked(e); setClosing(false); } } })} />
    </div>
  );
}

function Parties({ m }: { m: Row }) {
  const q = useList("/matter-parties", { matter: m.id });
  const [f, setF] = useState({ name: "", role: "opposing_party", organization: "" });
  const add = useAction(() => post("/matter-parties", { ...f, matter: m.id }), { success: "Party added", onSuccess: () => setF({ ...f, name: "", organization: "" }) });
  return (
    <Card title="Parties">
      <div className="mb-4 grid gap-2 sm:grid-cols-4 sm:items-end">
        <Input label="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <Input label="Organisation" value={f.organization} onChange={(e) => setF({ ...f, organization: e.target.value })} />
        <Select label="Role" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}
          options={["client", "opposing_party", "opposing_counsel", "witness", "related_party", "other"].map((r) => ({ value: r, label: label(r) }))} />
        <Button disabled={!f.name} loading={add.isPending} onClick={() => add.mutate()}>Add party</Button>
      </div>
      <DataTable rows={q.data} loading={q.isLoading} columns={[
        { key: "name", header: "Name" }, { key: "organization", header: "Organisation" },
        { key: "role", header: "Role", render: (r) => label(r.role) },
      ]} />
    </Card>
  );
}

function Conflicts({ m }: { m: Row }) {
  const q = useList("/conflict-checks", { matter: m.id });
  const [terms, setTerms] = useState("");
  const [resolving, setResolving] = useState<Row | null>(null);
  const run = useAction(() => post(`/matters/${m.id}/conflict-check`, { extra_terms: terms.split(",").map((t) => t.trim()).filter(Boolean) }), { success: (r) => `Conflict check: ${label(r.status)}` });
  const resolve = useAction((notes: string) => post(`/conflict-checks/${resolving!.id}/resolve`, { resolution_notes: notes }), { success: "Conflict resolved", onSuccess: () => setResolving(null) });
  return (
    <Card title="Conflict checks">
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <div className="min-w-[16rem] flex-1"><Input label="Extra names / organisations (comma separated)" value={terms} onChange={(e) => setTerms(e.target.value)} /></div>
        <Button icon={<Search className="h-4 w-4" />} loading={run.isPending} onClick={() => run.mutate()}>Run check</Button>
      </div>
      {(q.data ?? []).map((c) => (
        <div key={c.id} className="mb-3 rounded-lg border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm"><StatusPill status={c.status} /> · {dt(c.created_at)} · terms: {(c.search_terms ?? []).join(", ")}</span>
            {c.status === "potential_conflict" && <Button size="sm" onClick={() => setResolving(c)}>Record resolution</Button>}
          </div>
          {(c.results ?? []).length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-sm">
              {c.results.map((h: Row, i: number) => <li key={i}>{label(h.type)}: <b>{h.name}</b> {h.matter_number && `(${h.matter_number})`} — matched “{h.matched_term}”</li>)}
            </ul>
          )}
          {c.resolution_notes && <p className="mt-2 text-sm text-emerald-800">Resolution: {c.resolution_notes}</p>}
        </div>
      ))}
      {!q.isLoading && (q.data ?? []).length === 0 && <p className="text-sm text-slate-500">No conflict checks yet.</p>}
      <ConfirmDialog open={!!resolving} onClose={() => setResolving(null)} title="Record conflict resolution" reason="required"
        confirmLabel="Resolve" loading={resolve.isPending} onConfirm={(n) => resolve.mutate(n)} />
    </Card>
  );
}

export function TaskReviewButtons({ t }: { t: Row }) {
  const [rejecting, setRejecting] = useState(false);
  const review = useAction((a: { decision: string; comment?: string }) => post(`/tasks/${t.id}/review`, a), {
    success: (r) => `Task ${label(r.status)}`, onSuccess: () => setRejecting(false),
  });
  return (
    <span className="inline-flex gap-1">
      <Button size="sm" variant="success" loading={review.isPending} onClick={() => review.mutate({ decision: "approve", comment: "Approved" })}>Approve</Button>
      <Button size="sm" variant="secondary" onClick={() => setRejecting(true)}>Send back</Button>
      <ConfirmDialog open={rejecting} onClose={() => setRejecting(false)} title="Send task back" reason="required" confirmLabel="Send back"
        onConfirm={(c) => review.mutate({ decision: "reject", comment: c })} />
    </span>
  );
}

function Tasks({ m }: { m: Row }) {
  const { user } = useAuth();
  const q = useList(`/matters/${m.id}/tasks`);
  const staff = useStaff();
  const [adding, setAdding] = useState(false);
  const [comments, setComments] = useState<Row | null>(null);
  const [blocked, setBlocked] = useState<ApiError | null>(null);
  const move = useAction((a: { id: number; status: string }) => post(`/tasks/${a.id}/transition`, { status: a.status }), { success: (r) => `Task → ${label(r.status)}` });
  const next: Record<string, string[]> = { todo: ["in_progress", "done"], in_progress: ["in_review", "done"], in_review: [], done: ["in_progress"] };
  return (
    <Card title="Tasks" actions={!["closed", "archived"].includes(m.status) && <Button icon={<Plus className="h-4 w-4" />} onClick={() => setAdding(true)}>New task</Button>}>
      <BlockedActionAlert error={blocked} onDismiss={() => setBlocked(null)} />
      <DataTable rows={q.data} loading={q.isLoading} rowKey={(r) => r.id} columns={[
        { key: "title", header: "Task", render: (r) => <span>{r.title} {r.is_restricted && <Lock className="inline h-3 w-3 text-red-600" aria-label="restricted" />}</span> },
        { key: "priority", header: "Priority", render: (r) => <StatusPill status={r.priority} />, sortValue: (r) => r.priority_rank },
        { key: "assignee_name", header: "Assignee", render: (r) => r.assignee_name ?? "—" },
        { key: "due_date", header: "Due", render: (r) => <span className={r.is_overdue ? "font-semibold text-red-700" : ""}>{d(r.due_date)}</span> },
        { key: "status", header: "Status", render: (r) => <span><StatusPill status={r.status} />{r.requires_review && <Chip className="ml-1">review</Chip>}</span> },
        { key: "actions", header: "Actions", render: (r) => (
          <span className="flex flex-wrap gap-1">
            {r.status === "in_review" && (r.reviewer === user?.id || user?.role === "firm_admin")
              ? <TaskReviewButtons t={r} />
              : next[r.status].filter((s) => !(s === "done" && r.requires_review) && !(s === "in_review" && !r.requires_review)).map((s) => (
                <Button key={s} size="sm" variant="secondary" onClick={() => move.mutate({ id: r.id, status: s }, { onError: (e) => e.status === 409 && setBlocked(e) })}>→ {label(s)}</Button>
              ))}
            {r.status === "in_review" && r.reviewer !== user?.id && user?.role !== "firm_admin" && <span className="text-xs text-slate-500">awaiting reviewer</span>}
            <Button size="sm" variant="ghost" icon={<MessageSquare className="h-3.5 w-3.5" />} onClick={() => setComments(r)}>{r.comments_count}</Button>
          </span>
        ) },
      ]} />
      {adding && <NewTaskModal m={m} staff={staff.data ?? []} onClose={() => setAdding(false)} />}
      {comments && <CommentsModal task={comments} onClose={() => setComments(null)} />}
    </Card>
  );
}

function NewTaskModal({ m, staff, onClose }: { m: Row; staff: Row[]; onClose: () => void }) {
  const [f, setF] = useState({ title: "", priority: "medium", assignee: "", due_date: "", requires_review: false, reviewer: "", is_restricted: false, description: "" });
  const c = useAction(() => post(`/matters/${m.id}/tasks`, {
    ...f, assignee: f.assignee ? Number(f.assignee) : null, reviewer: f.reviewer ? Number(f.reviewer) : null, due_date: f.due_date || null,
  }), { success: "Task created", onSuccess: onClose });
  const people = staff.filter((u) => u.role !== "client").map((u) => ({ value: u.id, label: `${u.full_name} (${u.role})` }));
  return (
    <Modal open onClose={onClose} title="New task" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!f.title} loading={c.isPending} onClick={() => c.mutate()}>Create</Button></>}>
      <div className="space-y-3">
        <Input label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <Textarea label="Description" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Select label="Priority" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })} options={["urgent", "high", "medium", "low"].map((p) => ({ value: p, label: label(p) }))} />
          <Input label="Due date" type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} />
          <Select label="Assignee" value={f.assignee} onChange={(e) => setF({ ...f, assignee: e.target.value })} placeholder="Unassigned" options={people} />
          <Select label="Reviewer" value={f.reviewer} onChange={(e) => setF({ ...f, reviewer: e.target.value })} placeholder="None" options={people} />
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.requires_review} onChange={(e) => setF({ ...f, requires_review: e.target.checked })} /> Requires review before completion</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_restricted} onChange={(e) => setF({ ...f, is_restricted: e.target.checked })} /> Restricted (assistants cannot update)</label>
      </div>
    </Modal>
  );
}

function CommentsModal({ task, onClose }: { task: Row; onClose: () => void }) {
  const q = useList(`/tasks/${task.id}/comments`);
  const [body, setBody] = useState("");
  const add = useAction(() => post(`/tasks/${task.id}/comments`, { body }), { success: "Comment added", onSuccess: () => setBody("") });
  return (
    <Modal open onClose={onClose} title={`Comments — ${task.title}`}>
      <ul className="mb-3 space-y-2">
        {(q.data ?? []).map((c) => <li key={c.id} className="rounded-lg bg-slate-50 p-2 text-sm"><b>{c.author_name}</b> <span className="text-xs text-slate-500">{dt(c.created_at)}</span><p>{c.body}</p></li>)}
        {!q.isLoading && (q.data ?? []).length === 0 && <li className="text-sm text-slate-500">No comments yet.</li>}
      </ul>
      <Textarea label="Add a comment" value={body} onChange={(e) => setBody(e.target.value)} />
      <Button className="mt-2" disabled={!body.trim()} loading={add.isPending} onClick={() => add.mutate()}>Post comment</Button>
    </Modal>
  );
}

function Deadlines({ m }: { m: Row }) {
  const q = useList("/deadlines", { matter: m.id });
  const [f, setF] = useState({ title: "", kind: "filing", due_at: "", remind_days_before: "3" });
  const add = useAction(() => post("/deadlines", { ...f, matter: m.id, due_at: new Date(f.due_at).toISOString(), remind_days_before: Number(f.remind_days_before) }), { success: "Deadline added", onSuccess: () => setF({ ...f, title: "", due_at: "" }) });
  const met = useAction((id: number) => patch(`/deadlines/${id}`, { status: "met" }), { success: "Deadline marked as met" });
  return (
    <Card title="Deadlines & hearings">
      <div className="mb-4 grid gap-2 sm:grid-cols-5 sm:items-end">
        <Input label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <Select label="Kind" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} options={["filing", "hearing", "milestone", "limitation", "other"].map((k) => ({ value: k, label: label(k) }))} />
        <Input label="Due" type="datetime-local" value={f.due_at} onChange={(e) => setF({ ...f, due_at: e.target.value })} />
        <Input label="Remind days before" type="number" min="0" value={f.remind_days_before} onChange={(e) => setF({ ...f, remind_days_before: e.target.value })} />
        <Button disabled={!f.title || !f.due_at} loading={add.isPending} onClick={() => add.mutate()}>Add</Button>
      </div>
      <DataTable rows={q.data} loading={q.isLoading} columns={[
        { key: "title", header: "Title" }, { key: "kind", header: "Kind", render: (r) => label(r.kind) },
        { key: "due_at", header: "Due", render: (r) => <span className={r.status === "pending" && new Date(r.due_at) < new Date() ? "font-semibold text-red-700" : ""}>{dt(r.due_at)}</span>, sortValue: (r) => r.due_at },
        { key: "remind_days_before", header: "Reminder", render: (r) => `${r.remind_days_before} d before${r.reminder_sent_at ? " · sent" : ""}` },
        { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
        { key: "a", header: "", render: (r) => r.status === "pending" && <Button size="sm" variant="secondary" onClick={() => met.mutate(r.id)}>Mark met</Button> },
      ]} />
    </Card>
  );
}

function MatterDocuments({ m }: { m: Row }) {
  const q = useList("/documents", { matter: m.id });
  const [uploading, setUploading] = useState(false);
  const [versionFor, setVersionFor] = useState<Row | null>(null);
  const folders = Array.from(new Set((q.data ?? []).map((x) => x.folder || "(no folder)")));
  return (
    <Card title="Document folders" actions={<Button icon={<Upload className="h-4 w-4" />} onClick={() => setUploading(true)}>Upload</Button>}>
      {folders.length > 0 && <p className="mb-3 text-xs text-slate-500">Folders: {folders.join(" · ")}</p>}
      <DataTable rows={q.data} loading={q.isLoading} searchKeys={(r) => `${r.title} ${r.folder} ${(r.tags ?? []).join(" ")}`} columns={[
        { key: "folder", header: "Folder", render: (r) => r.folder || "—" },
        { key: "title", header: "Title", render: (r) => <b>{r.title}</b> },
        { key: "category", header: "Category", render: (r) => label(r.category) },
        { key: "visibility", header: "Visibility", render: (r) => label(r.visibility), hideOnMobile: true },
        { key: "updated_at", header: "Updated", render: (r) => dt(r.updated_at), hideOnMobile: true },
        { key: "a", header: "", render: (r) => <span className="flex flex-wrap gap-1"><DocButtons doc={r} /><Button size="sm" variant="secondary" onClick={() => setVersionFor(r)}>New version</Button></span> },
      ]} />
      <UploadDialog open={uploading} onClose={() => setUploading(false)} fixed={{ matter: m.id }} defaultCategory="contract" />
      <UploadDialog open={!!versionFor} onClose={() => setVersionFor(null)} title={`New version — ${versionFor?.title ?? ""}`} documentId={versionFor?.id} />
    </Card>
  );
}

export function ApprovalButtons({ a }: { a: Row }) {
  const [rejecting, setRejecting] = useState(false);
  const decide = useAction((x: { decision: "approve" | "reject"; comment: string }) => post(`/approvals/${a.id}/${x.decision}`, { comment: x.comment }), {
    success: (r) => `Approval ${r.status}`, onSuccess: () => setRejecting(false),
  });
  return (
    <span className="inline-flex gap-1">
      <Button size="sm" variant="success" icon={<CheckCircle2 className="h-3.5 w-3.5" />} loading={decide.isPending} onClick={() => decide.mutate({ decision: "approve", comment: "Approved" })}>Approve</Button>
      <Button size="sm" variant="secondary" icon={<XCircle className="h-3.5 w-3.5" />} onClick={() => setRejecting(true)}>Reject</Button>
      <ConfirmDialog open={rejecting} onClose={() => setRejecting(false)} title="Reject approval" danger reason="required" confirmLabel="Reject"
        onConfirm={(c) => decide.mutate({ decision: "reject", comment: c })} />
    </span>
  );
}

function Approvals({ m }: { m: Row }) {
  const { user } = useAuth();
  const q = useList("/approvals", { matter: m.id });
  const docs = useList("/documents", { matter: m.id });
  const staff = useStaff();
  const [f, setF] = useState({ title: "", approver: "", document: "" });
  const req = useAction(() => post("/approvals", { matter: m.id, title: f.title, approver: Number(f.approver), document: f.document ? Number(f.document) : null }), {
    success: "Approval requested", onSuccess: () => setF({ title: "", approver: "", document: "" }),
  });
  return (
    <Card title="Approvals">
      <div className="mb-4 grid gap-2 sm:grid-cols-4 sm:items-end">
        <Input label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <Select label="Approver" value={f.approver} onChange={(e) => setF({ ...f, approver: e.target.value })} placeholder="Select…"
          options={(staff.data ?? []).filter((u) => ["lawyer", "firm_admin", "notary"].includes(u.role) && u.id !== user?.id).map((u) => ({ value: u.id, label: u.full_name }))} />
        <Select label="Document (optional)" value={f.document} onChange={(e) => setF({ ...f, document: e.target.value })} placeholder="None"
          options={(docs.data ?? []).map((x) => ({ value: x.id, label: x.title }))} />
        <Button disabled={!f.title || !f.approver} loading={req.isPending} onClick={() => req.mutate()}>Request approval</Button>
      </div>
      <DataTable rows={q.data} loading={q.isLoading} columns={[
        { key: "title", header: "Title" }, { key: "requested_by_name", header: "Requested by" },
        { key: "approver_name", header: "Approver" }, { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
        { key: "comment", header: "Comment", hideOnMobile: true },
        { key: "a", header: "", render: (r) => r.status === "pending" && (r.approver === user?.id || user?.role === "firm_admin") && r.requested_by !== user?.id ? <ApprovalButtons a={r} /> : null },
      ]} />
    </Card>
  );
}

function Messages({ m }: { m: Row }) {
  const q = useList("/messages", { client: m.client, matter: m.id });
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const send = useAction(() => post("/messages", { client: m.client, matter: m.id, body, is_internal: internal }), { success: "Message sent", onSuccess: () => setBody("") });
  return (
    <Card title="Secure messages">
      <ul className="mb-4 max-h-[28rem] space-y-2 overflow-y-auto">
        {(q.data ?? []).map((x) => (
          <li key={x.id} className={`rounded-lg p-3 text-sm ${x.is_internal ? "border border-amber-300 bg-amber-50" : x.sender_role === "client" ? "bg-slate-100" : "bg-sky-50"}`}>
            <p className="text-xs text-slate-500"><b className="text-slate-800">{x.sender_name}</b> · {dt(x.created_at)} {x.is_internal && <Chip className="bg-amber-200">internal note — hidden from client</Chip>}</p>
            <p className="mt-1 whitespace-pre-line">{x.body}</p>
          </li>
        ))}
        {!q.isLoading && (q.data ?? []).length === 0 && <li className="text-sm text-slate-500">No messages yet.</li>}
      </ul>
      <Textarea label="Message" value={body} onChange={(e) => setBody(e.target.value)} />
      <div className="mt-2 flex items-center justify-between">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} /> Internal note (staff only)</label>
        <Button icon={<Send className="h-4 w-4" />} disabled={!body.trim()} loading={send.isPending} onClick={() => send.mutate()}>Send</Button>
      </div>
    </Card>
  );
}

function MatterInvoices({ m }: { m: Row }) {
  const q = useList("/invoices", { matter: m.id });
  return (
    <Card title="Invoices" actions={<Link to="/invoices"><Button variant="secondary">Billing</Button></Link>}>
      <DataTable rows={q.data} loading={q.isLoading} error={q.error} empty="No invoices for this matter." columns={[
        { key: "invoice_number", header: "Invoice", render: (r) => <span className="font-mono">{r.invoice_number}</span> },
        { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
        { key: "total", header: "Total", render: (r) => money(r.total, r.currency) },
        { key: "amount_paid", header: "Paid", render: (r) => money(r.amount_paid, r.currency) },
        { key: "due_date", header: "Due", render: (r) => d(r.due_date) },
      ]} />
    </Card>
  );
}

// ================================================================= reviews & approvals
export function MyReviews() {
  const { user } = useAuth();
  const tasks = useList("/tasks", { status: "in_review" });
  const approvals = useList("/approvals", { approver: user?.id, status: "pending" });
  const mine = (tasks.data ?? []).filter((t) => t.reviewer === user?.id || user?.role === "firm_admin");
  return (
    <div>
      <PageHeader title="My reviews & approvals" subtitle="Tasks awaiting my review and approvals assigned to me." />
      <div className="space-y-4">
        <Card title={`Tasks awaiting my review (${mine.length})`}>
          <DataTable rows={mine} loading={tasks.isLoading} empty="Nothing to review." columns={[
            { key: "title", header: "Task", render: (r) => <Link className="font-medium hover:underline" to={`/matters/${r.matter}`}>{r.title}</Link> },
            { key: "priority", header: "Priority", render: (r) => <StatusPill status={r.priority} /> },
            { key: "assignee_name", header: "Assignee" }, { key: "due_date", header: "Due", render: (r) => d(r.due_date) },
            { key: "a", header: "", render: (r) => <TaskReviewButtons t={r} /> },
          ]} />
        </Card>
        <Card title={`My approvals (${approvals.data?.length ?? 0})`}>
          <DataTable rows={approvals.data} loading={approvals.isLoading} empty="No pending approvals." columns={[
            { key: "title", header: "Approval", render: (r) => r.matter ? <Link className="font-medium hover:underline" to={`/matters/${r.matter}`}>{r.title}</Link> : r.title },
            { key: "requested_by_name", header: "Requested by" }, { key: "created_at", header: "Requested", render: (r) => dt(r.created_at) },
            { key: "a", header: "", render: (r) => <ApprovalButtons a={r} /> },
          ]} />
        </Card>
      </div>
    </div>
  );
}

export function NotFound({ what, back }: { what: string; back: string }) {
  return (
    <div className="card mx-auto mt-10 max-w-md p-8 text-center" role="alert">
      <h1 className="text-xl font-semibold">{what} not found</h1>
      <p className="mt-2 text-sm text-slate-500">It does not exist or you do not have access to it.</p>
      <Link to={back}><Button className="mt-4" variant="secondary">Go back</Button></Link>
    </div>
  );
}
