import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell, RequireAuth, RoleHome } from "./layout/AppShell";
import type { Role } from "./lib/auth";
import { Spinner } from "./components/ui";

// Route-level code splitting: each screen is its own chunk, loaded on first visit.
const AcceptInvitePage = lazy(() => import("./pages/auth/AuthPages").then((m) => ({ default: m.AcceptInvitePage })));
const ForgotPasswordPage = lazy(() => import("./pages/auth/AuthPages").then((m) => ({ default: m.ForgotPasswordPage })));
const LoginPage = lazy(() => import("./pages/auth/AuthPages").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() => import("./pages/auth/AuthPages").then((m) => ({ default: m.RegisterPage })));
const ResetPasswordPage = lazy(() => import("./pages/auth/AuthPages").then((m) => ({ default: m.ResetPasswordPage })));
const NotaryWorkbench = lazy(() => import("./pages/notary/NotaryWorkbench").then((m) => ({ default: m.NotaryWorkbench })));
const MatterDetail = lazy(() => import("./pages/lawyer/Lawyer").then((m) => ({ default: m.MatterDetail })));
const MattersList = lazy(() => import("./pages/lawyer/Lawyer").then((m) => ({ default: m.MattersList })));
const MyReviews = lazy(() => import("./pages/lawyer/Lawyer").then((m) => ({ default: m.MyReviews })));
const Dashboard = lazy(() => import("./pages/admin/Dashboard").then((m) => ({ default: m.Dashboard })));
const PortalBookings = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalBookings })));
const PortalDocuments = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalDocuments })));
const PortalIdentity = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalIdentity })));
const PortalInvoices = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalInvoices })));
const PortalMatters = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalMatters })));
const PortalMessages = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalMessages })));
const PortalOverview = lazy(() => import("./pages/portal/Portal").then((m) => ({ default: m.PortalOverview })));
const FirmPage = lazy(() => import("./pages/public/Public").then((m) => ({ default: m.FirmPage })));
const HomePage = lazy(() => import("./pages/public/Public").then((m) => ({ default: m.HomePage })));
const RequestSuccess = lazy(() => import("./pages/public/Public").then((m) => ({ default: m.RequestSuccess })));
const CalendarPage = lazy(() => import("./pages/staff/Calendar").then((m) => ({ default: m.CalendarPage })));
const ClientDetail = lazy(() => import("./pages/staff/Clients").then((m) => ({ default: m.ClientDetail })));
const ClientsPage = lazy(() => import("./pages/staff/Clients").then((m) => ({ default: m.ClientsPage })));
const TemplatesPage = lazy(() => import("./pages/staff/Templates").then((m) => ({ default: m.TemplatesPage })));
const InvoicesPage = lazy(() => import("./pages/staff/Invoices").then((m) => ({ default: m.InvoicesPage })));
const ReportsPage = lazy(() => import("./pages/staff/Reports").then((m) => ({ default: m.ReportsPage })));
const SettingsPage = lazy(() => import("./pages/staff/Settings").then((m) => ({ default: m.SettingsPage })));
const TenantsPage = lazy(() => import("./pages/staff/Platform").then((m) => ({ default: m.TenantsPage })));
const NotificationsPage = lazy(() => import("./pages/staff/Notifications").then((m) => ({ default: m.NotificationsPage })));

const STAFF: Role[] = ["firm_admin", "notary", "lawyer", "assistant"];

export default function App() {
  return (
    <Suspense fallback={<Spinner label="Loading…" />}>
    <Routes>
      {/* public */}
      <Route path="/" element={<HomePage />} />
      <Route path="/f/:slug" element={<FirmPage />} />
      <Route path="/f/:slug/success" element={<RequestSuccess />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/accept-invite" element={<AcceptInvitePage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/app" element={<RoleHome />} />

      {/* authenticated shell */}
      <Route element={<RequireAuth><AppShell /></RequireAuth>}>
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/dashboard" element={<RequireAuth roles={STAFF}><Dashboard /></RequireAuth>} />
        <Route path="/notary" element={<RequireAuth roles={["firm_admin", "notary", "assistant"]}><NotaryWorkbench /></RequireAuth>} />
        <Route path="/lawyer" element={<RequireAuth roles={["firm_admin", "lawyer", "assistant"]}><MattersList /></RequireAuth>} />
        <Route path="/lawyer/reviews" element={<RequireAuth roles={["firm_admin", "lawyer"]}><MyReviews /></RequireAuth>} />
        <Route path="/matters/:id" element={<RequireAuth roles={STAFF}><MatterDetail /></RequireAuth>} />
        <Route path="/calendar" element={<RequireAuth roles={STAFF}><CalendarPage /></RequireAuth>} />
        <Route path="/clients" element={<RequireAuth roles={STAFF}><ClientsPage /></RequireAuth>} />
        <Route path="/clients/:id" element={<RequireAuth roles={STAFF}><ClientDetail /></RequireAuth>} />
        <Route path="/templates" element={<RequireAuth roles={STAFF}><TemplatesPage /></RequireAuth>} />
        <Route path="/invoices" element={<RequireAuth roles={STAFF}><InvoicesPage /></RequireAuth>} />
        <Route path="/reports" element={<RequireAuth roles={["firm_admin"]}><ReportsPage /></RequireAuth>} />
        <Route path="/settings" element={<RequireAuth roles={STAFF}><SettingsPage /></RequireAuth>} />
        <Route path="/platform/tenants" element={<RequireAuth roles={["platform_admin"]}><TenantsPage /></RequireAuth>} />

        <Route path="/portal" element={<RequireAuth roles={["client"]}><PortalOverview /></RequireAuth>} />
        <Route path="/portal/bookings" element={<RequireAuth roles={["client"]}><PortalBookings /></RequireAuth>} />
        <Route path="/portal/identity" element={<RequireAuth roles={["client"]}><PortalIdentity /></RequireAuth>} />
        <Route path="/portal/matters" element={<RequireAuth roles={["client"]}><PortalMatters /></RequireAuth>} />
        <Route path="/portal/documents" element={<RequireAuth roles={["client"]}><PortalDocuments /></RequireAuth>} />
        <Route path="/portal/invoices" element={<RequireAuth roles={["client"]}><PortalInvoices /></RequireAuth>} />
        <Route path="/portal/messages" element={<RequireAuth roles={["client"]}><PortalMessages /></RequireAuth>} />
        <Route path="/portal/profile" element={<RequireAuth roles={["client"]}><SettingsPage /></RequireAuth>} />
      </Route>
      <Route path="*" element={<Navigate to="/app" replace />} />
    </Routes>
    </Suspense>
  );
}
