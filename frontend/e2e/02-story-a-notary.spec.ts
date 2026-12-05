import { expect, test } from "@playwright/test";
import { login, shot } from "./helpers";

const PDF = Buffer.from("%PDF-1.4\n% e2e original document (synthetic)\n%%EOF\n");

test("Story A: blocked completion → verify ID → upload original → complete with NJ reference", async ({ page }) => {
  await login(page, "notary1@benadir.example.com", /\/notary$/);

  // Open Demo Client A's in-progress act
  const openAct = async () => {
    await page.getByRole("tab", { name: "Notarial acts" }).click();
    await page.getByLabel("Status filter").selectOption("in_progress");
    await page.getByRole("row", { name: /Demo Client A/ }).first().click();
    await expect(page.getByRole("dialog", { name: /Notarial act #/ })).toBeVisible();
  };
  await openAct();
  const drawer = page.getByRole("dialog", { name: /Notarial act #/ });

  // 1) Complete is blocked and EVERY missing item is listed
  await drawer.getByRole("button", { name: "Complete act" }).click();
  const alert = drawer.getByRole("alert").filter({ hasText: "cannot be completed" });
  await expect(alert).toContainText("Client identity is not verified");
  await expect(alert).toContainText("Missing required evidence: original_document");
  await expect(alert).toContainText("act_completion_blocked");
  await shot(page, "02-story-a-blocked");
  await page.keyboard.press("Escape");

  // 2) Verify the pending identity check
  await page.getByRole("tab", { name: "ID checks" }).click();
  const idRow = page.getByRole("row", { name: /Demo Client A/ }).first();
  await idRow.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByText(/Identity check verified/)).toBeVisible();

  // 3) Upload the missing original document as evidence of the act
  await openAct();
  await drawer.getByRole("button", { name: "Upload new evidence" }).click();
  const up = page.getByRole("dialog", { name: "Upload evidence for this act" });
  await up.locator('input[type="file"]').setInputFiles({ name: "original-deed.pdf", mimeType: "application/pdf", buffer: PDF });
  await expect(up.getByLabel("Category")).toHaveValue("original_document");
  await up.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("Document uploaded")).toBeVisible();
  await expect(drawer.getByText("original-deed.pdf").first()).toBeVisible();

  // 4) Complete → success panel with NJ reference and DEMO e-signature badge
  await drawer.getByRole("button", { name: "Complete act" }).click();
  const ok = drawer.getByRole("status").filter({ hasText: "Act completed" });
  await expect(ok).toContainText(/NJ-\d{4}-\d{6}/);
  await expect(ok).toContainText("legally_compliant = false");
  await shot(page, "02-story-a-completed");
});
