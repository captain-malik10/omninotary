import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { post, type Row } from "../../lib/api";
import { useAction, useList } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { d, label, money } from "../../lib/format";
import { DataTable } from "../../components/DataTable";
import { StatusPill } from "../../components/StatusPill";
import { Button, Card, Input, PageHeader, Select } from "../../components/ui";
import { ConfirmDialog, Drawer, Modal } from "../../components/overlays";
import { DemoBadge } from "../../components/misc";
import { DocButtons } from "../../components/domain";

export function InvoicesPage() {
  const [status, setStatus] = useState("");
  const q = useList("/invoices", status ? { status } : {});
  const [open, setOpen] = useState<Row | null>(null);
  const [creating, setCreating] = useState(false);
  const current = (q.data ?? []).find((i) => i.id === open?.id) ?? open;
  return (
    <div>
      <PageHeader title="Invoices & payments" subtitle={<span className="inline-flex items-center gap-2">Server-side discounts and tax · payments in test mode <DemoBadge kind="TEST MODE" /></span>}
        actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>New invoice</Button>} />
      <Card>
        <DataTable rows={q.data} loading={q.isLoading} error={q.error} onRowClick={setOpen}
          searchKeys={(r) => `${r.invoice_number} ${r.client_name} ${r.status}`}
          toolbar={<Select aria-label="Status" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses"
            options={["draft", "issued", "partially_paid", "paid", "refunded", "void"].map((s) => ({ value: s, label: label(s) }))} />}
          columns={[
            { key: "invoice_number", header: "Invoice", render: (r) => <span className="font-mono font-semibold">{r.invoice_number}</span> },
            { key: "client_name", header: "Client" },
            { key: "status", header: "Status", render: (r) => <StatusPill status={r.status} /> },
            { key: "total", header: "Total", render: (r) => money(r.total, r.currency), sortValue: (r) => Number(r.total) },
            { key: "amount_paid", header: "Paid", render: (r) => money(r.amount_paid, r.currency), hideOnMobile: true },
            { key: "due_date", header: "Due", render: (r) => <span className={r.due_date && new Date(r.due_date) < new Date() && ["issued", "partially_paid"].includes(r.status) ? "font-semibold text-red-700" : ""}>{d(r.due_date)}</span> },
          ]} />
      </Card>
      {current && <InvoiceDrawer inv={current} onClose={() => setOpen(null)} />}
      {creating && <NewInvoiceModal onClose={() => setCreating(false)} onCreated={(r) => { setCreating(false); setOpen(r); }} />}
    </div>
  );
}

function InvoiceDrawer({ inv, onClose }: { inv: Row; onClose: () => void }) {
  const { user } = useAuth();
  const [refund, setRefund] = useState(false);
  const [amount, setAmount] = useState("");
  const issue = useAction(() => post(`/invoices/${inv.id}/issue`), { success: "Invoice issued" });
  const pay = useAction(() => post(`/invoices/${inv.id}/pay`, { method: "card_demo", ...(amount ? { amount } : {}) }), { success: (r) => `Paid in test mode — receipt ${r.receipt_number}`, onSuccess: () => setAmount("") });
  const doRefund = useAction((reason: string) => post(`/invoices/${inv.id}/refund`, { reason }), { success: "Refund recorded", onSuccess: () => setRefund(false) });
  const voidIt = useAction(() => post(`/invoices/${inv.id}/void`, { reason: "Voided from UI" }), { success: "Invoice voided" });
  return (
    <Drawer open onClose={onClose} title={`Invoice ${inv.invoice_number}`}>
      <p className="mb-3 text-sm"><StatusPill status={inv.status} /> · {inv.client_name} · due {d(inv.due_date)}</p>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs uppercase text-slate-500"><th>Line</th><th className="text-right">Qty × price</th><th className="text-right">Disc.</th><th className="text-right">Tax</th><th className="text-right">Total</th></tr></thead>
        <tbody>{inv.lines.map((l: Row) => (
          <tr key={l.id} className="border-t"><td className="py-1">{l.description}</td><td className="text-right">{l.quantity} × {money(l.unit_price)}</td><td className="text-right">{l.discount_percent}%</td><td className="text-right">{l.tax_rate}%</td><td className="text-right">{money(l.line_total)}</td></tr>
        ))}</tbody>
      </table>
      <dl className="mt-3 space-y-0.5 border-t pt-2 text-sm">
        {[["Subtotal", inv.subtotal], ["Discount", `-${inv.discount_total}`], ["Tax", inv.tax_total], ["Total", inv.total], ["Paid", inv.amount_paid], ["Balance", inv.balance_due]].map(([k, v]) => (
          <div key={k} className="flex justify-between"><dt className="text-slate-500">{k}</dt><dd className={k === "Total" ? "font-semibold" : ""}>{k === "Discount" ? `-${money(inv.discount_total)}` : money(v as string, inv.currency)}</dd></div>
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap items-end gap-2">
        {inv.status === "draft" && <Button loading={issue.isPending} onClick={() => issue.mutate()}>Issue</Button>}
        {["issued", "partially_paid"].includes(inv.status) && (
          <>
            <Input label="Amount (blank = full balance)" type="number" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
            <Button variant="success" loading={pay.isPending} onClick={() => pay.mutate()}>Record payment (TEST MODE)</Button>
          </>
        )}
        {["paid", "partially_paid"].includes(inv.status) && user?.role === "firm_admin" && <Button variant="secondary" onClick={() => setRefund(true)}>Refund</Button>}
        {["draft", "issued"].includes(inv.status) && Number(inv.amount_paid) === 0 && ["firm_admin", "lawyer"].includes(user?.role ?? "") && <Button variant="ghost" loading={voidIt.isPending} onClick={() => voidIt.mutate()}>Void</Button>}
      </div>
      <h3 className="mb-2 mt-6 text-sm font-semibold">Payments & receipts</h3>
      {inv.payments.length === 0 ? <p className="text-sm text-slate-500">No payments.</p> : (
        <ul className="space-y-2 text-sm">
          {inv.payments.map((p: Row) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-2">
              <span>{label(p.kind)} <b>{money(p.amount)}</b> · {label(p.method)} · {p.receipt_number} {p.is_test_mode && <DemoBadge kind="TEST MODE" />}</span>
              {p.receipt_document && <DocButtons doc={{ id: p.receipt_document, title: `Receipt ${p.receipt_number}`, current_version_number: 1 }} />}
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={refund} onClose={() => setRefund(false)} title="Refund (test mode)" reason="required" danger confirmLabel="Refund full amount paid"
        loading={doRefund.isPending} onConfirm={(r) => doRefund.mutate(r)} />
    </Drawer>
  );
}

function NewInvoiceModal({ onClose, onCreated }: { onClose: () => void; onCreated: (r: Row) => void }) {
  const clients = useList("/clients");
  const services = useList("/services");
  const [client, setClient] = useState("");
  const [due, setDue] = useState("");
  const [lines, setLines] = useState([{ service: "", description: "", quantity: "1", unit_price: "", discount_percent: "0", tax_rate: "" }]);
  const set = (i: number, k: string, v: string) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const m = useAction(() => post("/invoices", {
    client: Number(client), due_date: due || null,
    lines: lines.map((l) => ({
      service: l.service ? Number(l.service) : null, description: l.description || undefined, quantity: l.quantity || "1",
      unit_price: l.unit_price || null, discount_percent: l.discount_percent || "0", tax_rate: l.tax_rate === "" ? null : l.tax_rate,
    })),
  }), { success: (r) => `Invoice ${r.invoice_number} created (draft)`, onSuccess: onCreated });
  return (
    <Modal open onClose={onClose} title="New invoice" wide footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!client} loading={m.isPending} onClick={() => m.mutate()}>Create draft</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Select label="Client" value={client} onChange={(e) => setClient(e.target.value)} placeholder="Select…" options={(clients.data ?? []).map((c) => ({ value: c.id, label: c.display_name }))} />
        <Input label="Due date" type="date" value={due} onChange={(e) => setDue(e.target.value)} />
      </div>
      <p className="mb-1 mt-4 text-sm font-medium">Lines <span className="text-xs font-normal text-slate-500">(price and tax default from the service; totals are computed by the server)</span></p>
      {lines.map((l, i) => (
        <div key={i} className="mb-2 grid gap-2 rounded-lg border p-2 sm:grid-cols-7 sm:items-end">
          <div className="sm:col-span-2"><Select label="Service" value={l.service} onChange={(e) => set(i, "service", e.target.value)} placeholder="Custom line"
            options={(services.data ?? []).map((s) => ({ value: s.id, label: `${s.name} (${money(s.base_price)})` }))} /></div>
          <div className="sm:col-span-2"><Input label="Description" value={l.description} onChange={(e) => set(i, "description", e.target.value)} /></div>
          <Input label="Qty" type="number" step="0.01" value={l.quantity} onChange={(e) => set(i, "quantity", e.target.value)} />
          <Input label="Disc. %" type="number" step="0.01" value={l.discount_percent} onChange={(e) => set(i, "discount_percent", e.target.value)} />
          <Button variant="ghost" aria-label="Remove line" onClick={() => setLines(lines.filter((_, j) => j !== i))} disabled={lines.length === 1}><Trash2 className="h-4 w-4" /></Button>
          {!l.service && <><Input label="Unit price" type="number" step="0.01" value={l.unit_price} onChange={(e) => set(i, "unit_price", e.target.value)} />
            <Input label="Tax %" type="number" step="0.01" value={l.tax_rate} onChange={(e) => set(i, "tax_rate", e.target.value)} /></>}
        </div>
      ))}
      <Button variant="secondary" size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setLines([...lines, { service: "", description: "", quantity: "1", unit_price: "", discount_percent: "0", tax_rate: "" }])}>Add line</Button>
    </Modal>
  );
}
