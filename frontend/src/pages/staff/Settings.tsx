import { useState } from "react";
import { Plus, Save } from "lucide-react";
import { del, patch, post, type Row } from "../../lib/api";
import { useAction, useList, useOne } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { dt, label, money } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { Button, Card, Input, PageHeader, Select, Textarea } from "../../components/ui";
import { Tabs } from "../../components/overlays";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function SettingsPage() {
  const { user } = useAuth();
  const admin = user?.role === "firm_admin";
  const notary = user?.role === "notary";
  const [tab, setTab] = useState("profile");
  const tabs = [
    { id: "profile", label: "Profile" },
    ...(admin ? [{ id: "users", label: "Users & invitations" }, { id: "offices", label: "Offices" }, { id: "services", label: "Services & pricing" }] : []),
    ...(admin || notary ? [{ id: "availability", label: "Availability" }] : []),
    ...(admin ? [{ id: "jurisdiction", label: "Jurisdiction settings" }] : []),
  ];
  return (
    <div>
      <PageHeader title="Settings" />
      <Tabs tabs={tabs} active={tab} onChange={setTab} />
      {tab === "profile" && <Profile />}
      {tab === "users" && <Users />}
      {tab === "offices" && <Offices />}
      {tab === "services" && <Services />}
      {tab === "availability" && <Availability />}
      {tab === "jurisdiction" && <Jurisdiction />}
    </div>
  );
}

function Profile() {
  const { user, reload } = useAuth();
  const [f, setF] = useState({ full_name: user?.full_name ?? "", phone: user?.phone ?? "" });
  const m = useAction(() => patch("/auth/me", f), { success: "Profile saved", onSuccess: () => reload() });
  return (
    <Card title="My profile">
      <div className="grid max-w-xl gap-3">
        <Input label="Email" value={user?.email ?? ""} disabled />
        <Input label="Role" value={user?.role_name ?? ""} disabled />
        <Input label="Full name" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        <Input label="Phone" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
        <Button icon={<Save className="h-4 w-4" />} loading={m.isPending} onClick={() => m.mutate()} className="w-fit">Save</Button>
      </div>
    </Card>
  );
}

function Users() {
  const q = useList("/users");
  const inv = useList("/auth/invitations");
  const [f, setF] = useState({ email: "", role: "lawyer" });
  const invite = useAction(() => post("/auth/invite", f), { success: "Invitation sent (link printed in the server console)", onSuccess: () => setF({ ...f, email: "" }) });
  const toggle = useAction((u: Row) => patch(`/users/${u.id}`, { is_active: !u.is_active }), { success: "User updated" });
  return (
    <div className="space-y-4">
      <Card title="Invite a user">
        <div className="flex flex-wrap items-end gap-2">
          <Input label="Email" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <Select label="Role" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} options={["firm_admin", "notary", "lawyer", "assistant", "client"].map((r) => ({ value: r, label: label(r) }))} />
          <Button icon={<Plus className="h-4 w-4" />} disabled={!f.email} loading={invite.isPending} onClick={() => invite.mutate()}>Send invitation</Button>
        </div>
        {(inv.data ?? []).length > 0 && <p className="mt-3 text-xs text-slate-500">Pending: {(inv.data ?? []).filter((i) => !i.accepted_at).map((i) => `${i.email} (${i.role})`).join(", ") || "none"}</p>}
      </Card>
      <Card title="Users">
        <DataTable rows={q.data} loading={q.isLoading} searchKeys={(r) => `${r.full_name} ${r.email} ${r.role}`} columns={[
          { key: "full_name", header: "Name" }, { key: "email", header: "Email" }, { key: "role", header: "Role", render: (r) => label(r.role) },
          { key: "last_login", header: "Last login", render: (r) => dt(r.last_login), hideOnMobile: true },
          { key: "is_active", header: "Active", render: (r) => <Button size="sm" variant="secondary" onClick={() => toggle.mutate(r)}>{r.is_active ? "Active — deactivate" : "Inactive — activate"}</Button> },
        ]} />
      </Card>
    </div>
  );
}

function Offices() {
  const q = useList("/offices");
  const [f, setF] = useState({ name: "", address: "", timezone: "Africa/Mogadishu" });
  const add = useAction(() => post("/offices", f), { success: "Office added", onSuccess: () => setF({ ...f, name: "", address: "" }) });
  return (
    <Card title="Offices">
      <div className="mb-4 grid gap-2 sm:grid-cols-4 sm:items-end">
        <Input label="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <Input label="Address" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />
        <Input label="Timezone" value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} />
        <Button disabled={!f.name} loading={add.isPending} onClick={() => add.mutate()}>Add office</Button>
      </div>
      <DataTable rows={q.data} loading={q.isLoading} columns={[{ key: "name", header: "Name" }, { key: "address", header: "Address" }, { key: "timezone", header: "Timezone" }]} />
    </Card>
  );
}

function Services() {
  const q = useList("/services");
  const empty = { name: "", category: "other", base_price: "0.00", tax_rate: "0", duration_minutes: "30", required_documents: "identity", modes: "in_person", description: "" };
  const [f, setF] = useState(empty);
  const [editing, setEditing] = useState<number | null>(null);
  const payload = () => ({
    ...f, duration_minutes: Number(f.duration_minutes),
    required_documents: f.required_documents.split(",").map((s) => s.trim()).filter(Boolean),
    modes: f.modes.split(",").map((s) => s.trim()).filter(Boolean),
  });
  const save = useAction(() => (editing ? patch(`/services/${editing}`, payload()) : post("/services", payload())), {
    success: "Service saved", onSuccess: () => { setF(empty); setEditing(null); },
  });
  const toggle = useAction((s: Row) => patch(`/services/${s.id}`, { is_active: !s.is_active }), { success: "Service updated" });
  return (
    <div className="space-y-4">
      <Card title={editing ? "Edit service" : "New service"}>
        <div className="grid gap-2 sm:grid-cols-4">
          <Input label="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <Select label="Category" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}
            options={["affidavit", "acknowledgment", "certified_copy", "witnessing", "legal_consultation", "other"].map((c) => ({ value: c, label: label(c) }))} />
          <Input label="Base price (USD)" type="number" step="0.01" value={f.base_price} onChange={(e) => setF({ ...f, base_price: e.target.value })} />
          <Input label="Tax rate %" type="number" step="0.01" value={f.tax_rate} onChange={(e) => setF({ ...f, tax_rate: e.target.value })} />
          <Input label="Duration (min)" type="number" value={f.duration_minutes} onChange={(e) => setF({ ...f, duration_minutes: e.target.value })} />
          <Input label="Required documents" hint="identity, original_document, supporting…" value={f.required_documents} onChange={(e) => setF({ ...f, required_documents: e.target.value })} />
          <Input label="Modes" hint="in_person, remote_demo" value={f.modes} onChange={(e) => setF({ ...f, modes: e.target.value })} />
          <Textarea label="Description" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        </div>
        <div className="mt-3 flex gap-2">
          <Button disabled={!f.name} loading={save.isPending} onClick={() => save.mutate()}>{editing ? "Save changes" : "Add service"}</Button>
          {editing && <Button variant="secondary" onClick={() => { setEditing(null); setF(empty); }}>Cancel</Button>}
        </div>
      </Card>
      <Card title="Service catalog">
        <DataTable rows={q.data} loading={q.isLoading} columns={[
          { key: "name", header: "Service" }, { key: "category", header: "Category", render: (r) => label(r.category) },
          { key: "base_price", header: "Price", render: (r) => money(r.base_price) }, { key: "tax_rate", header: "Tax", render: (r) => `${r.tax_rate}%` },
          { key: "required_documents", header: "Required docs", render: (r) => (r.required_documents ?? []).map(label).join(", "), hideOnMobile: true },
          { key: "a", header: "", render: (r) => <span className="flex gap-1">
            <Button size="sm" variant="secondary" onClick={() => { setEditing(r.id); setF({ name: r.name, category: r.category, base_price: r.base_price, tax_rate: r.tax_rate, duration_minutes: String(r.duration_minutes), required_documents: (r.required_documents ?? []).join(", "), modes: (r.modes ?? []).join(", "), description: r.description }); }}>Edit</Button>
            <Button size="sm" variant="ghost" onClick={() => toggle.mutate(r)}>{r.is_active ? "Deactivate" : "Activate"}</Button></span> },
        ]} />
      </Card>
    </div>
  );
}

function Availability() {
  const { user } = useAuth();
  const q = useList("/availabilities", user?.role === "notary" ? { notary: user.id } : {});
  const notaries = useList(user?.role === "firm_admin" ? "/users" : null, { role: "notary" });
  const offices = useList("/offices");
  const [f, setF] = useState({ notary: user?.role === "notary" ? String(user.id) : "", office: "", weekday: "5", start_time: "08:00", end_time: "16:00" });
  const add = useAction(() => post("/availabilities", { ...f, notary: Number(f.notary), office: Number(f.office), weekday: Number(f.weekday) }), { success: "Availability added" });
  const remove = useAction((id: number) => del(`/availabilities/${id}`), { success: "Removed" });
  return (
    <Card title="Notary availability">
      <div className="mb-4 grid gap-2 sm:grid-cols-6 sm:items-end">
        {user?.role === "firm_admin" && <Select label="Notary" value={f.notary} onChange={(e) => setF({ ...f, notary: e.target.value })} placeholder="Select…" options={(notaries.data ?? []).map((n) => ({ value: n.id, label: n.full_name }))} />}
        <Select label="Office" value={f.office} onChange={(e) => setF({ ...f, office: e.target.value })} placeholder="Select…" options={(offices.data ?? []).map((o) => ({ value: o.id, label: o.name }))} />
        <Select label="Weekday" value={f.weekday} onChange={(e) => setF({ ...f, weekday: e.target.value })} options={WEEKDAYS.map((w, i) => ({ value: i, label: w }))} />
        <Input label="From" type="time" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} />
        <Input label="To" type="time" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} />
        <Button disabled={!f.notary || !f.office} loading={add.isPending} onClick={() => add.mutate()}>Add</Button>
      </div>
      <DataTable rows={q.data} loading={q.isLoading} columns={[
        { key: "notary_name", header: "Notary" }, { key: "weekday", header: "Day", render: (r) => WEEKDAYS[r.weekday], sortValue: (r) => r.weekday },
        { key: "start_time", header: "From" }, { key: "end_time", header: "To" },
        { key: "a", header: "", render: (r) => <Button size="sm" variant="ghost" onClick={() => remove.mutate(r.id)}>Remove</Button> },
      ]} />
    </Card>
  );
}

function Jurisdiction() {
  const { user, reload } = useAuth();
  const tenant = useOne(user?.tenant ? `/tenants/${user.tenant.id}` : null);
  const [text, setText] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const value = text ?? JSON.stringify(tenant.data?.jurisdiction_settings ?? {}, null, 2);
  const save = useAction(() => patch(`/tenants/${user!.tenant!.id}`, { jurisdiction_settings: JSON.parse(value) }), { success: "Jurisdiction settings saved", onSuccess: () => reload() });
  return (
    <Card title="Jurisdiction settings (JSON)">
      <p className="mb-2 text-sm text-slate-600">Legal validity, e-signature recognition, remote notarization, retention and ID validity are jurisdiction-dependent and configurable here. Nothing claims legal validity by default.</p>
      <Textarea aria-label="Jurisdiction settings JSON" rows={14} className="font-mono text-xs" value={value} onChange={(e) => { setText(e.target.value); try { JSON.parse(e.target.value); setErr(""); } catch { setErr("Invalid JSON"); } }} />
      {err && <p className="mt-1 text-xs text-red-700">{err}</p>}
      <Button className="mt-3" disabled={!!err} loading={save.isPending} onClick={() => save.mutate()}>Save</Button>
    </Card>
  );
}
