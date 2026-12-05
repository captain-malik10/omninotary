import { expect, test } from "@playwright/test";
import { API, apiToken, auth, login, shot } from "./helpers";

test("Horizon admin cannot see Benadir clients or matters", async ({ page, request }) => {
  const lt = await apiToken(request, "lawyer1@benadir.example.com");
  const matters = (await (await request.get(`${API}/matters?page_size=50`, auth(lt))).json()).results;
  const benadirMatter = matters.find((m: { matter_number: string }) => m.matter_number === "MAT-2026-0005");
  expect(benadirMatter).toBeTruthy();

  await login(page, "admin@horizon.example.com", /\/dashboard$/);
  await page.goto("/clients");
  await expect(page.getByRole("row", { name: /Horizon Demo Client/ })).toBeVisible();
  await expect(page.getByText(/Demo Client [ABCD]\b/)).toHaveCount(0);
  await expect(page.getByText("Kaah Trading")).toHaveCount(0);

  await page.goto("/lawyer");
  await expect(page.getByRole("row", { name: /Horizon — confidential merger/ })).toBeVisible();
  await expect(page.getByText("Kaah Trading Co. — distribution agreement")).toHaveCount(0);

  await page.goto(`/matters/${benadirMatter.id}`);
  await expect(page.getByRole("heading", { name: "Matter not found" })).toBeVisible();
  await shot(page, "05-tenant-isolation-not-found");
});
