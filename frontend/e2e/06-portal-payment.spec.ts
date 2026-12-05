import { expect, test } from "@playwright/test";
import { login, shot } from "./helpers";

test("client pays an invoice in TEST MODE and opens the receipt", async ({ page, request }) => {
  await login(page, "client.d@benadir.example.com", /\/portal$/);
  await page.goto("/portal/invoices");
  await page.getByRole("button", { name: "Pay (TEST MODE)" }).first().click();
  const dlg = page.getByRole("dialog", { name: /Pay INV-/ });
  await expect(dlg.getByText("TEST MODE").first()).toBeVisible();
  await dlg.getByRole("button", { name: /\(TEST\)/ }).click();
  await expect(page.getByText(/Paid in TEST MODE — receipt RCT-/)).toBeVisible();

  // The receipt opens through a 5-minute signed URL (/api/files/<token>); headless Chromium cannot render the PDF tab,
  // so we capture the signed request and fetch it to check it really is the PDF receipt.
  const signed = page.context().waitForEvent("request", { predicate: (r) => r.url().includes("/api/files/") });
  await page.getByRole("button", { name: "Receipt" }).first().click();
  const fileUrl = (await signed).url();
  const pdf = await request.get(fileUrl);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
  await shot(page, "06-portal-paid-receipt");
});
