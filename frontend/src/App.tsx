import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell, RequireAuth, RoleHome } from "./layout/AppShell";
import { AcceptInvitePage, ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from "./pages/auth/AuthPages";
import { NotaryWorkbench } from "./pages/notary/NotaryWorkbench";
import { MatterDetail, MattersList, MyReviews } from "./pages/lawyer/Lawyer";
import { Dashboard } from "./pages/admin/Dashboard";
import {
  PortalBookings, PortalDocuments, PortalIdentity, PortalInvoices, PortalMatters, PortalMessages, PortalOverview,
} from "./pages/portal/Portal";
import { FirmPage, HomePage, RequestSuccess } from "./pages/public/Public";
import { CalendarPage } from "./pages/staff/Calendar";
import { ClientDetail, ClientsPage } from "./pages/staff/Clients";
import { TemplatesPage } from "./pages/staff/Templates";
import { InvoicesPage } from "./pages/staff/Invoices";
import { ReportsPage } from "./pages/staff/Reports";
import { SettingsPage } from "./pages/staff/Settings";
import { TenantsPage } from "./pages/staff/Platform";
import { NotificationsPage } from "./pages/staff/Notifications";
import type { Role } from "./lib/auth";

const STAFF: Role[] = ["firm_admin", "notary", "lawyer", "assistant"];

export default function App() {
  return (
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
  );
}
