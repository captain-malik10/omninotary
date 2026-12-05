import { expect, test } from "@playwright/test";
import { login, shot } from "./helpers";

test("Story B: close blocked → lawyer2 approves review + approval → lawyer1 closes MAT-2026-0005", async ({ page }) => {
  const openMatter = async () => {
    await page.goto("/lawyer");
    await page.getByRole("row", { name: /MAT-2026-0005/ }).click();
    await expect(page.getByRole("heading", { level: 1, name: /MAT-2026-0005/ })).toBeVisible();
  };

  // lawyer1 tries to close → blocked with both reasons
  await login(page, "lawyer1@benadir.example.com", /\/lawyer$/);
  await openMatter();
  await page.getByRole("button", { name: "Close matter" }).click();
  await page.getByRole("dialog", { name: /Close MAT-2026-0005/ }).getByRole("button", { name: "Close matter" }).click();
  const alert = page.getByRole("alert").filter({ hasText: "cannot be closed" });
  await expect(alert).toContainText("task(s) are not done");
  await expect(alert).toContainText("approval(s) are not approved");
  await shot(page, "03-story-b-close-blocked");

  // lawyer2 approves the task review and the pending approval
  await login(page, "lawyer2@benadir.example.com", /\/lawyer$/);
  await page.goto("/lawyer/reviews");
  await page.getByRole("row", { name: /Prepare final agreement for signature/ }).getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText(/Task Done/i)).toBeVisible();
  await page.getByRole("row", { name: /Approve final distribution agreement/ }).getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText(/Approval approved/i)).toBeVisible();
  await shot(page, "03-story-b-reviews-approved");

  // lawyer1 closes the matter
  await login(page, "lawyer1@benadir.example.com", /\/lawyer$/);
  await openMatter();
  await page.getByRole("button", { name: "Close matter" }).click();
  const dlg = page.getByRole("dialog", { name: /Close MAT-2026-0005/ });
  await dlg.getByLabel(/Comment/).fill("Signed and delivered (e2e).");
  await dlg.getByRole("button", { name: "Close matter" }).click();
  await expect(page.getByText("Matter closed")).toBeVisible();
  await expect(page.getByRole("button", { name: "Archive" })).toBeVisible();
  await shot(page, "03-story-b-closed");
});
