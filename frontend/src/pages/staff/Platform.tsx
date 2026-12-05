import { useState } from "react";
import { Plus } from "lucide-react";
import { patch, post } from "../../lib/api";
import { useAction, useList } from "../../lib/hooks";
import { dt, label } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { Button, Card, Input, PageHeader, Select } from "../../components/ui";

/** Platform administrator: tenants, plans, activation. */
export function TenantsPage() {
  const q = useList("/tenants");
  const [f, setF] = useState({ name: "", slug: "", plan: "standard" });
  const add = useAction(() => post("/tenants", { ...f, jurisdiction_settings: { currency: "USD", identity_check_validity_days: 365 } }), {
    success: "Tenant created", onSuccess: () => setF({ name: "", slug: "", plan: "standard" }),
  });
  const update = useAction((a: { id: number; body: Record<string, unknown> }) => patch(`/tenants/${a.id}`, a.body), { success: "Tenant updated" });
  const plans = ["free", "standard", "professional", "enterprise"].map((p) => ({ value: p, label: label(p) }));
  return (
    <div>
      <PageHeader title="Tenants" subtitle="Firms on the platform, their plans and status." />
      <Card title="New tenant" className="mb-4">
        <div className="grid gap-2 sm:grid-cols-4 sm:items-end">
          <Input label="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <Input label="Slug" value={f.slug} onChange={(e) => setF({ ...f, slug: e.target.value })} />
          <Select label="Plan" value={f.plan} onChange={(e) => setF({ ...f, plan: e.target.value })} options={plans} />
          <Button icon={<Plus className="h-4 w-4" />} disabled={!f.name || !f.slug} loading={add.isPending} onClick={() => add.mutate()}>Create</Button>
        </div>
      </Card>
      <Card>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} columns={[
          { key: "name", header: "Tenant", render: (r) => <b>{r.name}</b> },
          { key: "slug", header: "Slug", render: (r) => <code>{r.slug}</code> },
          { key: "plan", header: "Plan", render: (r) => (
            <Select aria-label={`Plan for ${r.name}`} value={r.plan} options={plans} onChange={(e) => update.mutate({ id: r.id, body: { plan: e.target.value } })} />
          ) },
          { key: "is_active", header: "Status", render: (r) => (
            <Button size="sm" variant={r.is_active ? "secondary" : "success"} onClick={() => update.mutate({ id: r.id, body: { is_active: !r.is_active } })}>
              {r.is_active ? "Active — suspend" : "Suspended — activate"}
            </Button>
          ) },
          { key: "created_at", header: "Created", render: (r) => dt(r.created_at) },
        ]} />
      </Card>
    </div>
  );
}
