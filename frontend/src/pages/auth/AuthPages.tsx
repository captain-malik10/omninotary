import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import logo from "../../assets/brand/omniteckno-logo-dark.png";
import { api, fieldErrors, toApiError } from "../../lib/api";
import { ROLE_HOME, useAuth } from "../../lib/auth";
import { DemoBanner } from "../../components/misc";
import { Button, Input } from "../../components/ui";

function AuthLayout({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-navy">
      <DemoBanner />
      <div className="flex flex-1 items-center justify-center p-4">
        <div className="w-full max-w-md">
          <div className="mb-6 text-center">
            <img src={logo} alt="OmniTeckno" className="mx-auto h-20 w-auto max-w-full object-contain sm:h-24" />
            <p className="mt-3 text-sm font-semibold uppercase tracking-widest text-brand">OmniNotary &amp; Legal Services</p>
          </div>
          <div className="rounded-2xl bg-white p-6 shadow-xl">
            <h1 className="text-xl font-semibold">{title}</h1>
            {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
            <div className="mt-5">{children}</div>
          </div>
          <p className="mt-4 text-center text-xs text-slate-text">
            <Link to="/" className="hover:text-white">Public service directory</Link> · Demo password for all accounts: <code>Demo@12345</code>
          </p>
        </div>
      </div>
    </div>
  );
}

function reportError(e: unknown) {
  const err = toApiError(e);
  const fe = fieldErrors(err);
  toast.error(fe.length ? fe.join(" · ") : err.message);
}

const loginSchema = z.object({ email: z.string().email("Enter a valid email"), password: z.string().min(1, "Password is required") });

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });
  const onSubmit = handleSubmit(async (v) => {
    try {
      const u = await login(v.email, v.password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : ROLE_HOME[u.role], { replace: true });
    } catch (e) {
      reportError(e);
    }
  });
  return (
    <AuthLayout title="Sign in" subtitle="Notaries, lawyers, staff and clients">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Input label="Email" type="email" autoComplete="username" {...register("email")} error={errors.email?.message} />
        <Input label="Password" type="password" autoComplete="current-password" {...register("password")} error={errors.password?.message} />
        <Button type="submit" className="w-full" loading={isSubmitting}>Sign in</Button>
      </form>
      <div className="mt-4 flex justify-between text-sm">
        <Link to="/forgot-password" className="text-brand-dark hover:underline">Forgot password?</Link>
        <Link to="/register" className="text-brand-dark hover:underline">Client registration</Link>
      </div>
    </AuthLayout>
  );
}

const registerSchema = z.object({
  tenant_slug: z.string().min(2, "Firm code is required"),
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Enter a valid email"),
  phone: z.string().optional(),
  password: z.string().min(8, "At least 8 characters"),
});

export function RegisterPage() {
  const { acceptTokens } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema), defaultValues: { tenant_slug: params.get("firm") ?? "benadir" },
  });
  const onSubmit = handleSubmit(async (v) => {
    try {
      const r = await api.post("/auth/register", v);
      acceptTokens(r.data);
      toast.success("Welcome! Your client portal is ready.");
      navigate("/portal", { replace: true });
    } catch (e) {
      reportError(e);
    }
  });
  return (
    <AuthLayout title="Create a client account" subtitle="Register with your firm's code (e.g. benadir)">
      <form onSubmit={onSubmit} className="space-y-3" noValidate>
        <Input label="Firm code" {...register("tenant_slug")} error={errors.tenant_slug?.message} />
        <Input label="Full name" autoComplete="name" {...register("full_name")} error={errors.full_name?.message} />
        <Input label="Email" type="email" autoComplete="email" {...register("email")} error={errors.email?.message} />
        <Input label="Phone (optional)" autoComplete="tel" {...register("phone")} />
        <Input label="Password" type="password" autoComplete="new-password" {...register("password")} error={errors.password?.message} />
        <Button type="submit" className="w-full" loading={isSubmitting}>Create account</Button>
      </form>
      <p className="mt-4 text-sm"><Link to="/login" className="text-brand-dark hover:underline">Already registered? Sign in</Link></p>
    </AuthLayout>
  );
}

export function AcceptInvitePage() {
  const { acceptTokens } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const schema = z.object({ full_name: z.string().min(2, "Required"), password: z.string().min(8, "At least 8 characters"), phone: z.string().optional() });
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const onSubmit = handleSubmit(async (v) => {
    try {
      const r = await api.post("/auth/accept-invite", { ...v, token: params.get("token") });
      acceptTokens(r.data);
      navigate(ROLE_HOME[r.data.user.role as keyof typeof ROLE_HOME], { replace: true });
    } catch (e) {
      reportError(e);
    }
  });
  return (
    <AuthLayout title="Accept invitation" subtitle="Set up your account to join the firm">
      <form onSubmit={onSubmit} className="space-y-3" noValidate>
        <Input label="Full name" {...register("full_name")} error={errors.full_name?.message} />
        <Input label="Phone (optional)" {...register("phone")} />
        <Input label="Password" type="password" autoComplete="new-password" {...register("password")} error={errors.password?.message} />
        <Button type="submit" className="w-full" loading={isSubmitting} disabled={!params.get("token")}>Join</Button>
        {!params.get("token") && <p className="text-xs text-red-700">The invitation link is missing its token.</p>}
      </form>
    </AuthLayout>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <AuthLayout title="Reset your password" subtitle="We'll email a reset link (printed to the server console in this demo).">
      {sent ? <p className="text-sm text-slate-700">If the account exists, a reset link has been sent.</p> : (
        <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault(); setBusy(true);
          try { await api.post("/auth/password-reset", { email }); setSent(true); } catch (err) { reportError(err); } finally { setBusy(false); }
        }}>
          <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" className="w-full" loading={busy}>Send reset link</Button>
        </form>
      )}
      <p className="mt-4 text-sm"><Link to="/login" className="text-brand-dark hover:underline">Back to sign in</Link></p>
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <AuthLayout title="Choose a new password">
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true);
        try {
          await api.post("/auth/password-reset/confirm", { uid: params.get("uid"), token: params.get("token"), new_password: pw });
          toast.success("Password updated — please sign in.");
          navigate("/login");
        } catch (err) { reportError(err); } finally { setBusy(false); }
      }}>
        <Input label="New password" type="password" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} />
        <Button type="submit" className="w-full" loading={busy}>Update password</Button>
      </form>
    </AuthLayout>
  );
}
