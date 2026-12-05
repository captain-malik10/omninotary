import { useMemo, useState } from "react";
import { addDays, format, isSameDay, parseISO, startOfWeek } from "date-fns";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { post, type Row } from "../../lib/api";
import { useAction, useList } from "../../lib/hooks";
import { label, localToIso } from "../../lib/format";
import { STATUS_HEX, StatusPill } from "../../components/StatusPill";
import { Button, Input, PageHeader, Select, Textarea } from "../../components/ui";
import { Modal } from "../../components/overlays";
import { AppointmentActions, useStaff } from "../../components/domain";
import { LiveIndicator } from "../../components/misc";

/** Week view of appointments, filterable per notary, coloured by status. */
export function CalendarPage() {
  const [weekStart, setWeekStart] = useState(() => startOfWeek(new Date(), { weekStartsOn: 6 })); // Saturday
  const [notary, setNotary] = useState("");
  const [selected, setSelected] = useState<Row | null>(null);
  const [booking, setBooking] = useState(false);
  const days = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));
  const params: Record<string, unknown> = { start_at__gte: weekStart.toISOString(), start_at__lte: addDays(weekStart, 7).toISOString() };
  if (notary) params.notary = notary;
  const q = useList("/appointments", params);
  const notaries = useStaff("notary");
  const byDay = useMemo(() => days.map((dday) => (q.data ?? []).filter((a) => isSameDay(parseISO(a.start_at), dday))
    .sort((a, b) => a.start_at.localeCompare(b.start_at))), [q.data, weekStart]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div>
      <PageHeader title="Calendar" subtitle="Week view (Saturday–Friday). Confirmed and rescheduled slots are protected against double-booking."
        actions={<>
          <LiveIndicator prefixes={["/appointments"]} />
          <Select aria-label="Notary" className="w-52" value={notary} onChange={(e) => setNotary(e.target.value)} placeholder="All notaries"
            options={(notaries.data ?? []).map((n) => ({ value: n.id, label: n.full_name }))} />
          <Button variant="secondary" aria-label="Previous week" onClick={() => setWeekStart(addDays(weekStart, -7))}><ChevronLeft className="h-4 w-4" /></Button>
          <Button variant="secondary" onClick={() => setWeekStart(startOfWeek(new Date(), { weekStartsOn: 6 }))}>This week</Button>
          <Button variant="secondary" aria-label="Next week" onClick={() => setWeekStart(addDays(weekStart, 7))}><ChevronRight className="h-4 w-4" /></Button>
          <Button icon={<Plus className="h-4 w-4" />} onClick={() => setBooking(true)}>New appointment</Button>
        </>} />
      <div className="mb-3 flex flex-wrap gap-3 text-xs">
        {Object.entries(STATUS_HEX).map(([k, c]) => <span key={k} className="inline-flex items-center gap-1"><span className="h-3 w-3 rounded" style={{ background: c }} />{label(k)}</span>)}
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        {days.map((day, i) => (
          <section key={i} className={`card min-h-[10rem] p-2 ${isSameDay(day, new Date()) ? "ring-2 ring-brand" : ""}`} aria-label={format(day, "EEEE d MMMM")}>
            <h2 className="mb-2 text-xs font-semibold uppercase text-slate-500">{format(day, "EEE d MMM")}{day.getDay() === 5 && <span className="ml-1 normal-case text-slate-400">(closed)</span>}</h2>
            <ul className="space-y-1">
              {byDay[i].map((a) => (
                <li key={a.id}>
                  <button onClick={() => setSelected(a)} className="w-full rounded-md border-l-4 bg-slate-50 px-2 py-1 text-left text-xs hover:bg-sky-50"
                    style={{ borderColor: STATUS_HEX[a.status] ?? "#94a3b8" }}>
                    <span className="font-semibold">{format(parseISO(a.start_at), "HH:mm")}</span> {a.client_name}
                    <span className="block truncate text-slate-500">{a.service_name} · {a.notary_name ?? "unassigned"}</span>
                  </button>
                </li>
              ))}
              {byDay[i].length === 0 && <li className="text-xs text-slate-400">—</li>}
            </ul>
          </section>
        ))}
      </div>
      {selected && (
        <Modal open onClose={() => setSelected(null)} title={`${selected.client_name} — ${selected.service_name}`}>
          <p className="text-sm">{format(parseISO(selected.start_at), "EEEE d MMM yyyy, HH:mm")}–{format(parseISO(selected.end_at), "HH:mm")}</p>
          <p className="mt-1 text-sm">Notary: {selected.notary_name ?? "unassigned"} · Fee: {selected.fee ? `$${selected.fee}` : "—"}</p>
          <p className="mt-1 text-sm">Status: <StatusPill status={selected.status} /> {selected.status_reason && <span className="text-slate-500">— {selected.status_reason}</span>}</p>
          {selected.notes && <p className="mt-2 text-sm text-slate-600">{selected.notes}</p>}
          <div className="mt-4"><AppointmentActions appt={selected} notaries={notaries.data ?? []} /></div>
        </Modal>
      )}
      {booking && <StaffBookingModal notaries={notaries.data ?? []} onClose={() => setBooking(false)} />}
    </div>
  );
}

function StaffBookingModal({ notaries, onClose }: { notaries: Row[]; onClose: () => void }) {
  const clients = useList("/clients");
  const services = useList("/services", { is_active: true });
  const offices = useList("/offices");
  const [f, setF] = useState({ client: "", service: "", office: "", notary: "", start_at: "", notes: "" });
  const m = useAction(() => post("/appointments", {
    client: Number(f.client), service: Number(f.service), office: f.office ? Number(f.office) : null,
    notary: f.notary ? Number(f.notary) : null, start_at: localToIso(f.start_at), notes: f.notes,
  }), { success: "Appointment requested", onSuccess: onClose });
  return (
    <Modal open onClose={onClose} title="New appointment" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
      <Button disabled={!f.client || !f.service || !f.start_at} loading={m.isPending} onClick={() => m.mutate()}>Create request</Button></>}>
      <div className="space-y-3">
        <Select label="Client" value={f.client} onChange={(e) => setF({ ...f, client: e.target.value })} placeholder="Select…" options={(clients.data ?? []).map((c) => ({ value: c.id, label: c.display_name }))} />
        <Select label="Service" value={f.service} onChange={(e) => setF({ ...f, service: e.target.value })} placeholder="Select…" options={(services.data ?? []).map((s) => ({ value: s.id, label: s.name }))} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Select label="Office" value={f.office} onChange={(e) => setF({ ...f, office: e.target.value })} placeholder="—" options={(offices.data ?? []).map((o) => ({ value: o.id, label: o.name }))} />
          <Select label="Notary (optional)" value={f.notary} onChange={(e) => setF({ ...f, notary: e.target.value })} placeholder="—" options={notaries.map((n) => ({ value: n.id, label: n.full_name }))} />
        </div>
        <Input label="Start" type="datetime-local" value={f.start_at} onChange={(e) => setF({ ...f, start_at: e.target.value })} />
        <Textarea label="Notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
        <p className="text-xs text-slate-500">Created as “requested”; confirm it from the calendar to assign the notary and fee.</p>
      </div>
    </Modal>
  );
}
