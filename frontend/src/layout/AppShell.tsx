import { Suspense, useState, type ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, Bell, Briefcase, Building2, CalendarDays, ClipboardCheck, FileSignature, FileText, Gavel, Home, LogOut,
  Menu, MessageSquare, Receipt, ScrollText, Settings, ShieldCheck, Stamp, UserRound, Users, X,
} from "lucide-react";
import logo from "../assets/brand/omniteckno-logo-dark.png";
import { getOne } from "../lib/api";
import { ROLE_HOME, useAuth, type Role } from "../lib/auth";
import { DemoBanner } from "../components/misc";
import { Spinner, cx } from "../components/ui";

interface NavItem { to: string; label: string; icon: ReactNode }

const I = (C: typeof Home) => <C className="h-4 w-4" aria-hidden />;
const NAV: Record<Role, NavItem[]> = {
  platform_admin: [
    { to: "/platform/tenants", label: "Tenants", icon: I(Building2) },
    { to: "/dashboard", label: "Dashboard", icon: I(BarChart3) },
    { to: "/reports", label: "Reports & audit", icon: I(ScrollText) },
  ],
  firm_admin: [
    { to: "/dashboard", label: "Dashboard", icon: I(BarChart3) },
    { to: "/calendar", label: "Calendar", icon: I(CalendarDays) },
    { to: "/notary", label: "Notary workbench", icon: I(Stamp) },
    { to: "/lawyer", label: "Matters", icon: I(Briefcase) },
    { to: "/clients", label: "Clients & intake", icon: I(Users) },
    { to: "/templates", label: "Templates", icon: I(FileSignature) },
    { to: "/invoices", label: "Invoices", icon: I(Receipt) },
    { to: "/reports", label: "Reports & audit", icon: I(ScrollText) },
    { to: "/settings", label: "Settings", icon: I(Settings) },
  ],
  notary: [
    { to: "/notary", label: "Notary workbench", icon: I(Stamp) },
    { to: "/calendar", label: "Calendar", icon: I(CalendarDays) },
    { to: "/clients", label: "Clients", icon: I(Users) },
    { to: "/templates", label: "Templates", icon: I(FileSignature) },
    { to: "/dashboard", label: "Dashboard", icon: I(BarChart3) },
    { to: "/settings", label: "Settings", icon: I(Settings) },
  ],
  lawyer: [
    { to: "/lawyer", label: "Lawyer workbench", icon: I(Briefcase) },
    { to: "/lawyer/reviews", label: "My reviews & approvals", icon: I(ClipboardCheck) },
    { to: "/clients", label: "Clients & intake", icon: I(Users) },
    { to: "/templates", label: "Templates", icon: I(FileSignature) },
    { to: "/invoices", label: "Invoices", icon: I(Receipt) },
    { to: "/calendar", label: "Calendar", icon: I(CalendarDays) },
    { to: "/dashboard", label: "Dashboard", icon: I(BarChart3) },
    { to: "/settings", label: "Settings", icon: I(Settings) },
  ],
  assistant: [
    { to: "/calendar", label: "Calendar", icon: I(CalendarDays) },
    { to: "/notary", label: "Appointments & IDs", icon: I(Stamp) },
    { to: "/clients", label: "Clients & intake", icon: I(Users) },
    { to: "/lawyer", label: "Matters", icon: I(Briefcase) },
    { to: "/invoices", label: "Invoices", icon: I(Receipt) },
    { to: "/dashboard", label: "Dashboard", icon: I(BarChart3) },
    { to: "/settings", label: "Settings", icon: I(Settings) },
  ],
  client: [
    { to: "/portal", label: "Overview", icon: I(Home) },
    { to: "/portal/bookings", label: "Bookings", icon: I(CalendarDays) },
    { to: "/portal/identity", label: "Identity", icon: I(ShieldCheck) },
    { to: "/portal/matters", label: "Matters", icon: I(Gavel) },
    { to: "/portal/documents", label: "Documents", icon: I(FileText) },
    { to: "/portal/invoices", label: "Invoices", icon: I(Receipt) },
    { to: "/portal/messages", label: "Messages", icon: I(MessageSquare) },
  ],
};

function NotificationBell() {
  const navigate = useNavigate();
  const { data } = useQuery({
    queryKey: ["/notifications/unread-count"],
    queryFn: () => getOne<{ unread: number }>("/notifications/unread-count"),
    refetchInterval: 20000,
  });
  const n = data?.unread ?? 0;
  return (
    <button onClick={() => navigate("/notifications")} className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100"
      aria-label={`Notifications, ${n} unread`}>
      <Bell className="h-5 w-5" aria-hidden />
      {n > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-[1.1rem] rounded-full bg-danger px-1 text-center text-[10px] font-bold text-white">{n > 99 ? "99+" : n}</span>}
    </button>
  );
}

function Sidebar({ role, onNavigate }: { role: Role; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col bg-navy text-slate-300">
      <Link to={ROLE_HOME[role]} className="flex items-center justify-center gap-2 border-b border-navy-line px-4 py-5" onClick={onNavigate}>
        <img src={logo} alt="OmniTeckno" className="h-14 w-auto max-w-full object-contain" />
      </Link>
      <p className="px-4 pt-3 text-[11px] font-semibold uppercase tracking-wider text-brand">OmniNotary &amp; Legal</p>
      <ul className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {NAV[role].map((item) => (
          <li key={item.to}>
            <NavLink to={item.to} end={item.to === "/portal" || item.to === "/lawyer"} onClick={onNavigate}
              className={({ isActive }) => cx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm",
                isActive ? "bg-brand-dark text-white" : "hover:bg-navy-700 hover:text-white")}>
              {item.icon}{item.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <p className="border-t border-navy-line px-4 py-3 text-[11px] text-slate-text">OmniTeckno · Project 17 demo</p>
    </nav>
  );
}

export function AppShell() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <div className="flex min-h-screen flex-col">
      <DemoBanner />
      <div className="flex flex-1">
        <aside className="sticky top-0 hidden h-screen w-60 shrink-0 lg:block"><Sidebar role={user.role} /></aside>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
            <div className="absolute inset-0 bg-navy/60" onClick={() => setOpen(false)} />
            <div className="relative h-full w-64"><Sidebar role={user.role} onNavigate={() => setOpen(false)} />
              <button className="absolute right-2 top-3 rounded p-1 text-white" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>
            </div>
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-slate-200 bg-white/95 px-3 py-2 backdrop-blur">
            <button className="rounded-lg p-2 hover:bg-slate-100 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
            <div className="min-w-0 flex-1 truncate text-xs text-slate-500 sm:text-sm">{user.tenant?.name ?? "Platform administration"}</div>
            <NotificationBell />
            <div className="relative">
              <button onClick={() => setMenu((m) => !m)} aria-expanded={menu} aria-haspopup="menu"
                className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-100">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-dark text-xs font-semibold text-white">
                  {user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
                </span>
                <span className="hidden text-left sm:block">
                  <span className="block text-sm font-medium leading-tight text-slate-900">{user.full_name}</span>
                  <span className="block text-xs leading-tight text-slate-500">{user.role_name}</span>
                </span>
              </button>
              {menu && (
                <div role="menu" className="absolute right-0 mt-1 w-52 rounded-lg border bg-white p-1 shadow-lg" onMouseLeave={() => setMenu(false)}>
                  <button role="menuitem" className="flex w-full items-center gap-2 rounded px-3 py-2 text-sm hover:bg-slate-100"
                    onClick={() => { setMenu(false); navigate(user.role === "client" ? "/portal/profile" : "/settings"); }}>
                    <UserRound className="h-4 w-4" /> Profile
                  </button>
                  <button role="menuitem" className="flex w-full items-center gap-2 rounded px-3 py-2 text-sm text-red-700 hover:bg-red-50"
                    onClick={async () => { await logout(); navigate("/login"); }}>
                    <LogOut className="h-4 w-4" /> Sign out
                  </button>
                </div>
              )}
            </div>
          </header>
          <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 overflow-x-hidden p-3 sm:p-6">
            <Suspense fallback={<Spinner label="Loading…" />}><Outlet /></Suspense>
          </main>
        </div>
      </div>
    </div>
  );
}

export function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Restoring session…" />;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  if (roles && !roles.includes(user.role) && user.role !== "platform_admin") return <Navigate to={ROLE_HOME[user.role]} replace />;
  return <>{children}</>;
}

export function RoleHome() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  return <Navigate to={user ? ROLE_HOME[user.role] : "/login"} replace />;
}
