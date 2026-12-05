import { useState } from "react";
import { AlertTriangle, BadgeDollarSign, Briefcase, CalendarCheck2, Download, IdCard, ListTodo, Stamp } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { downloadBlob, toApiError } from "../../lib/api";
import { useOne } from "../../lib/hooks";
import { label, money } from "../../lib/format";
import { useAuth } from "../../lib/auth";
import { STATUS_HEX } from "../../components/StatusPill";
import { Button, Card, ErrorState, Input, PageHeader, Spinner, StatCard } from "../../components/ui";
import { DemoBadge, LiveIndicator } from "../../components/misc";
import { toast } from "sonner";

const PALETTE = ["#0047b8", "#00aeff", "#38bdf8", "#6366f1", "#10b981", "#f59e0b", "#ef4444", "#94a3b8"];

export function Dashboard() {
  const { user } = useAuth();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const params: Record<string, string> = {};
  if (from) params.date_from = from;
  if (to) params.date_to = to;
  const q = useOne("/reports/overview", params);
  const r = q.data;
  const exportCsv = () => downloadBlob("/reports/export", "operational-report.csv", params).catch((e) => toast.error(toApiError(e).message));

  return (
    <div>
      <PageHeader title={user?.role === "firm_admin" || user?.role === "platform_admin" ? "Firm dashboard" : "Operations dashboard"}
        subtitle="Workload, revenue and alerts. Default window: last 30 days → next 30 days."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <Input label="From" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
            <Input label="To" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
            <LiveIndicator prefixes={["/reports/overview"]} />
            <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={exportCsv}>Export CSV</Button>
          </div>
        } />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorState error={q.error} /> : r && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <StatCard label="Appointments in window" value={r.appointments.total} icon={<CalendarCheck2 className="h-5 w-5" />}
              hint={`${r.appointments.by_status.requested} awaiting confirmation`} />
            <StatCard label="Pending verifications" value={r.pending_verifications} tone="warning" icon={<IdCard className="h-5 w-5" />} hint="identity checks to review" />
            <StatCard label="Open matters" value={r.matters.open} icon={<Briefcase className="h-5 w-5" />} hint={`${r.matters.by_status.conflict_check} in conflict check`} />
            <StatCard label="Overdue tasks" value={r.overdue_tasks} tone={r.overdue_tasks ? "danger" : "success"} icon={<ListTodo className="h-5 w-5" />} />
            <StatCard label="Notarial acts completed" value={r.notarial_acts.completed} tone="success" icon={<Stamp className="h-5 w-5" />} />
            {r.revenue_visible && r.revenue ? (
              <StatCard label="Net revenue" value={money(r.revenue.net, r.revenue.currency)} tone="success" icon={<BadgeDollarSign className="h-5 w-5" />}
                hint={<span className="inline-flex items-center gap-1">paid {money(r.revenue.paid)} · refunded {money(r.revenue.refunded)} <DemoBadge kind="TEST MODE" /></span>} />
            ) : (
              <StatCard label="Revenue" value="—" hint="Visible to firm admins and lawyers only" icon={<BadgeDollarSign className="h-5 w-5" />} />
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Appointments by status">
              <div className="h-64">
                <ResponsiveContainer>
                  <BarChart data={Object.entries(r.appointments.by_status).map(([k, v]) => ({ status: label(k), key: k, count: v }))}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="status" tick={{ fontSize: 11 }} interval={0} angle={-20} textAnchor="end" height={50} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                      {Object.keys(r.appointments.by_status).map((k) => <Cell key={k} fill={STATUS_HEX[k] ?? "#00aeff"} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            {r.revenue_visible && r.revenue ? (
              <Card title={<span className="flex items-center gap-2">Revenue ({r.revenue.currency}) <DemoBadge kind="TEST MODE" /></span>}>
                <div className="h-64">
                  <ResponsiveContainer>
                    <BarChart data={[{ name: "Paid", v: Number(r.revenue.paid) }, { name: "Refunded", v: Number(r.revenue.refunded) }, { name: "Net", v: Number(r.revenue.net) }]}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="name" /><YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: number) => money(v)} />
                      <Bar dataKey="v" name="Amount" radius={[4, 4, 0, 0]}>
                        <Cell fill="#10b981" /><Cell fill="#ef4444" /><Cell fill="#0047b8" />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            ) : (
              <Card title="Matters by status">
                <MattersPie data={r.matters.by_status} />
              </Card>
            )}
            <Card title="Notarial volume by act type">
              <div className="h-64">
                {Object.keys(r.notarial_acts.by_type).length === 0 ? <p className="text-sm text-slate-500">No completed acts in this window.</p> : (
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={Object.entries(r.notarial_acts.by_type).map(([k, v]) => ({ name: label(k), value: v }))} dataKey="value" nameKey="name" outerRadius={90} label>
                        {Object.keys(r.notarial_acts.by_type).map((k, i) => <Cell key={k} fill={PALETTE[i % PALETTE.length]} />)}
                      </Pie>
                      <Legend /><Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </div>
            </Card>
            <Card title="Workload per staff member">
              <div className="h-64">
                <ResponsiveContainer>
                  <BarChart data={r.workload.map((w: Record<string, unknown>) => ({ ...w, name: String(w.name).split(" ").slice(0, 2).join(" ") }))} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 11 }} />
                    <Tooltip /><Legend />
                    <Bar dataKey="upcoming_appointments" name="Upcoming appts" stackId="a" fill="#0047b8" />
                    <Bar dataKey="open_tasks" name="Open tasks" stackId="a" fill="#00aeff" />
                    <Bar dataKey="open_matters" name="Open matters" stackId="a" fill="#10b981" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <Card title="Alerts">
            {r.alerts.length === 0 ? <p className="text-sm text-slate-500">No alerts.</p> : (
              <ul className="space-y-2">
                {r.alerts.map((a: { level: string; message: string }, i: number) => (
                  <li key={i} className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${a.level === "danger" ? "bg-red-50 text-red-800" : a.level === "warning" ? "bg-amber-50 text-amber-800" : "bg-sky-50 text-sky-800"}`}>
                    <AlertTriangle className="h-4 w-4" aria-hidden /> {a.message}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

function MattersPie({ data }: { data: Record<string, number> }) {
  const rows = Object.entries(data).filter(([, v]) => v > 0).map(([k, v]) => ({ name: label(k), value: v }));
  return (
    <div className="h-64">
      <ResponsiveContainer>
        <PieChart>
          <Pie data={rows} dataKey="value" nameKey="name" outerRadius={90} label>
            {rows.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
          </Pie>
          <Legend /><Tooltip />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
