import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import axios from "axios";
import { CheckCircle2, Clock, FileCheck2, Gavel, ShieldCheck, Stamp } from "lucide-react";
import logo from "../../assets/brand/omniteckno-logo-dark.png";
import { toApiError, fieldErrors } from "../../lib/api";
import { dt, label, money } from "../../lib/format";
import { Button, Input, Select, Spinner, Textarea } from "../../components/ui";
import { DemoBadge, DemoBanner, FileUpload } from "../../components/misc";
import { SlotPicker } from "../../components/SlotPicker";
import { toast } from "sonner";

function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <DemoBanner />
      <header className="bg-navy">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <Link to="/" className="shrink-0"><img src={logo} alt="OmniTeckno" className="h-10 w-auto object-contain sm:h-12" /></Link>
          <nav className="flex gap-2 text-sm">
            <Link to="/f/benadir" className="rounded-lg px-3 py-1.5 text-slate-200 hover:bg-navy-700">Services</Link>
            <Link to="/login" className="rounded-lg bg-brand-dark px-3 py-1.5 font-medium text-white hover:bg-[#003a96]">Sign in</Link>
          </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="bg-navy py-4 text-center text-xs text-slate-text">
        OmniNotary &amp; Legal Services · OmniTeckno Project 17 · Assessment build — no legal validity is claimed.
      </footer>
    </div>
  );
}

export function HomePage() {
  const features = [
    { icon: <Stamp className="h-6 w-6" />, title: "Notarial services", text: "Affidavits, acknowledgments, certified copies and witnessing, with an append-only journal." },
    { icon: <ShieldCheck className="h-6 w-6" />, title: "Identity checks", text: "Evidence upload, review, expiry handling and clear rejection reasons." },
    { icon: <Gavel className="h-6 w-6" />, title: "Legal matters", text: "Conflict checks, tasks, deadlines, versioned documents and approvals." },
    { icon: <FileCheck2 className="h-6 w-6" />, title: "Client portal", text: "Bookings, secure messages, downloads and test-mode payments." },
  ];
  return (
    <PublicLayout>
      <section className="bg-navy pb-16 pt-10 text-white">
        <div className="mx-auto max-w-6xl px-4">
          <p className="text-sm font-semibold uppercase tracking-widest text-brand">OmniNotary &amp; Legal Services</p>
          <h1 className="mt-3 max-w-3xl text-3xl font-semibold text-white sm:text-5xl">Notary and legal work, in one secure place.</h1>
          <p className="mt-4 max-w-2xl text-slate-300">Book a notary, follow your matter, share documents and pay invoices — for firms and their clients.</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/f/benadir"><Button className="px-5 py-2.5">Book a notary service</Button></Link>
            <Link to="/login"><Button variant="secondary" className="px-5 py-2.5">Staff &amp; client sign in</Button></Link>
          </div>
        </div>
      </section>
      <section className="mx-auto -mt-8 grid max-w-6xl gap-4 px-4 sm:grid-cols-2 lg:grid-cols-4">
        {features.map((f) => (
          <div key={f.title} className="card p-5">
            <div className="mb-3 inline-flex rounded-lg bg-brand/10 p-2 text-brand-dark">{f.icon}</div>
            <h2 className="text-base font-semibold">{f.title}</h2>
            <p className="mt-1 text-sm text-slate-600">{f.text}</p>
          </div>
        ))}
      </section>
      <section className="mx-auto max-w-6xl px-4 py-10 text-sm text-slate-600">
        <p>Demo firms: <Link className="text-brand-dark underline" to="/f/benadir">Benadir Notary &amp; Law Chambers</Link> · <Link className="text-brand-dark underline" to="/f/horizon">Horizon Legal Partners</Link></p>
      </section>
    </PublicLayout>
  );
}

interface Service { id: number; name: string; category: string; description: string; base_price: string; tax_rate: string; duration_minutes: number; required_documents: string[]; modes: string[] }

export function FirmPage() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const firm = useQuery({ queryKey: ["public", slug], queryFn: async () => (await axios.get(`/api/public/${slug}`)).data });
  const services = useQuery({ queryKey: ["public-services", slug], queryFn: async () => (await axios.get<Service[]>(`/api/public/${slug}/services`)).data });
  const [service, setService] = useState<Service | null>(null);
  const [f, setF] = useState({ full_name: "", email: "", phone: "", client_type: "individual", company_name: "", office: "", mode: "in_person", notes: "", start_at: "", consent: false });
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!service) return;
    setBusy(true);
    const fd = new FormData();
    Object.entries({ ...f, service: service.id, consent_data_processing: f.consent }).forEach(([k, v]) => {
      if (k !== "consent" && v !== "" && v !== null) fd.append(k, String(v));
    });
    files.forEach((x) => fd.append("files", x));
    try {
      const r = await axios.post(`/api/public/${slug}/appointment-requests`, fd);
      navigate(`/f/${slug}/success`, { state: r.data });
    } catch (err) {
      const ae = toApiError(err);
      const fe = fieldErrors(ae);
      toast.error(fe.length ? fe.join(" · ") : ae.message);
    } finally {
      setBusy(false);
    }
  };

  if (firm.isError) return <PublicLayout><p className="p-10 text-center">Firm not found.</p></PublicLayout>;
  return (
    <PublicLayout>
      <section className="mx-auto max-w-6xl px-4 py-8">
        {!firm.data ? <Spinner /> : (
          <>
            <h1 className="text-2xl font-semibold">{firm.data.name}</h1>
            <p className="text-sm text-slate-500">{firm.data.offices.map((o: { name: string; address: string }) => `${o.name} — ${o.address}`).join(" · ")}</p>
          </>
        )}
        <h2 className="mb-3 mt-6 text-lg font-semibold">Service directory</h2>
        {services.isLoading ? <Spinner /> : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(services.data ?? []).map((s) => (
              <button key={s.id} type="button" onClick={() => { setService(s); setF({ ...f, start_at: "" }); document.getElementById("request")?.scrollIntoView({ behavior: "smooth" }); }}
                className={`card p-4 text-left transition hover:border-brand ${service?.id === s.id ? "ring-2 ring-brand" : ""}`} aria-pressed={service?.id === s.id}>
                <p className="text-xs font-semibold uppercase tracking-wide text-brand-dark">{label(s.category)}</p>
                <p className="mt-1 font-semibold text-slate-900">{s.name}</p>
                <p className="mt-1 line-clamp-2 text-sm text-slate-600">{s.description}</p>
                <p className="mt-3 flex items-center justify-between text-sm">
                  <span className="font-semibold">{money(s.base_price)} <span className="text-xs font-normal text-slate-500">+{s.tax_rate}% tax</span></span>
                  <span className="inline-flex items-center gap-1 text-slate-500"><Clock className="h-3.5 w-3.5" /> {s.duration_minutes} min</span>
                </p>
                {s.required_documents.length > 0 && <p className="mt-2 text-xs text-slate-500">Bring: {s.required_documents.map(label).join(", ")}</p>}
              </button>
            ))}
          </div>
        )}

        <form id="request" onSubmit={submit} className="card mt-8 p-5" noValidate>
          <h2 className="text-lg font-semibold">Appointment request {service && <span className="text-brand-dark">— {service.name}</span>}</h2>
          {!service ? <p className="mt-2 text-sm text-slate-500">Select a service above to start.</p> : (
            <div className="mt-4 grid gap-6 lg:grid-cols-2">
              <div className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input label="Full name" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
                  <Input label="Email" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
                  <Input label="Phone" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
                  <Select label="Client type" value={f.client_type} onChange={(e) => setF({ ...f, client_type: e.target.value })}
                    options={[{ value: "individual", label: "Individual" }, { value: "business", label: "Business" }]} />
                </div>
                {f.client_type === "business" && <Input label="Company name" value={f.company_name} onChange={(e) => setF({ ...f, company_name: e.target.value })} />}
                <div className="grid gap-3 sm:grid-cols-2">
                  <Select label="Office" value={f.office} onChange={(e) => setF({ ...f, office: e.target.value })} placeholder="Any office"
                    options={(firm.data?.offices ?? []).map((o: { id: number; name: string }) => ({ value: o.id, label: o.name }))} />
                  <Select label="Mode" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}
                    options={service.modes.map((m) => ({ value: m, label: m === "remote_demo" ? "Remote (DEMO)" : label(m) }))} />
                </div>
                {f.mode === "remote_demo" && <p className="text-xs text-amber-700"><DemoBadge /> Remote mode is a demo, not legally valid remote online notarization.</p>}
                <Textarea label="Notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
                <div>
                  <p className="label">Supporting files (optional, up to 5)</p>
                  <FileUpload multiple onFiles={(fl) => setFiles(fl.slice(0, 5))} label={files.length ? `${files.length} file(s) selected` : "Attach files"} />
                </div>
                <label className="flex items-start gap-2 text-sm">
                  <input type="checkbox" className="mt-1" checked={f.consent} onChange={(e) => setF({ ...f, consent: e.target.checked })} />
                  <span>I consent to the processing of my personal data to handle this request (required).</span>
                </label>
              </div>
              <div>
                <SlotPicker slug={slug} serviceId={service.id} value={f.start_at} onChange={(v) => setF({ ...f, start_at: v })} />
                {f.start_at && <p className="mt-3 text-sm">Selected: <b>{dt(f.start_at)}</b></p>}
                <Button type="submit" className="mt-6 w-full" loading={busy} disabled={!f.full_name || !f.email || !f.start_at || !f.consent}>Send request</Button>
                <p className="mt-2 text-xs text-slate-500">The office confirms availability and the fee. You can create a portal account with the same email to follow it.</p>
              </div>
            </div>
          )}
        </form>
      </section>
    </PublicLayout>
  );
}

export function RequestSuccess() {
  const { slug = "" } = useParams();
  const { state } = useLocation() as { state: { appointment?: { id: number; service: string; start_at: string; quoted_fee: string; status: string }; message?: string } | null };
  return (
    <PublicLayout>
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <CheckCircle2 className="mx-auto h-14 w-14 text-success" aria-hidden />
        <h1 className="mt-4 text-2xl font-semibold">Request received</h1>
        {state?.appointment ? (
          <p className="mt-2 text-slate-600">{state.appointment.service} on <b>{dt(state.appointment.start_at)}</b> · quoted fee {money(state.appointment.quoted_fee)} · status <b>{label(state.appointment.status)}</b></p>
        ) : <p className="mt-2 text-slate-600">Your request was submitted.</p>}
        <p className="mt-2 text-sm text-slate-500">{state?.message}</p>
        <div className="mt-6 flex justify-center gap-3">
          <Link to={`/register?firm=${slug}`}><Button>Create a portal account</Button></Link>
          <Link to={`/f/${slug}`}><Button variant="secondary">Back to services</Button></Link>
        </div>
      </div>
    </PublicLayout>
  );
}
