import { expect, test } from "@playwright/test";
import { login, shot } from "./helpers";

const ROLES: { email: string; home: RegExp; heading: RegExp }[] = [
  { email: "admin@benadir.example.com", home: /\/dashboard$/, heading: /Firm dashboard/ },
  { email: "notary1@benadir.example.com", home: /\/notary$/, heading: /Notary workbench/ },
  { email: "lawyer1@benadir.example.com", home: /\/lawyer$/, heading: /Lawyer workbench/ },
  { email: "assistant@benadir.example.com", home: /\/calendar$/, heading: /Calendar/ },
  { email: "client.d@benadir.example.com", home: /\/portal$/, heading: /Welcome, Demo Client D/ },
  { email: "platform.admin@example.com", home: /\/platform\/tenants$/, heading: /Tenants/ },
];

test("each role signs in and lands on its home screen", async ({ page }) => {
  for (const r of ROLES) {
    await login(page, r.email, r.home);
    await expect(page.getByRole("heading", { level: 1, name: r.heading })).toBeVisible();
    await expect(page.getByText("Demo environment — no legal validity is claimed", { exact: false })).toBeVisible();
    if (r.email.startsWith("admin@")) await shot(page, "01-firm-admin-dashboard");
  }
  await shot(page, "01-platform-admin-tenants");
});
