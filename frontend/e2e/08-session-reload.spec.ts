import { expect, test } from "@playwright/test";
import { login, shot } from "./helpers";

const refreshToken = (page: import("@playwright/test").Page) =>
  page.evaluate(() => localStorage.getItem("omninotary.refresh"));

test("reloads (including during boot/refresh) keep the user signed in with refresh rotation ON", async ({ page }) => {
  await login(page, "client.d@benadir.example.com", /\/portal$/);
  const heading = page.getByRole("heading", { level: 1, name: /Welcome, Demo Client D/ });
  await expect(heading).toBeVisible();

  // 1) Rapid reloads that interrupt the app while it boots (the case that used to log users out — D64).
  for (let i = 0; i < 4; i++) await page.reload({ waitUntil: "commit" });
  await page.waitForLoadState("networkidle");
  await expect(heading).toBeVisible();

  // 2) Force a real refresh (drop the access token) → rotation happens, the new refresh token is persisted.
  const before = await refreshToken(page);
  await page.evaluate(() => sessionStorage.removeItem("omninotary.access"));
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(heading).toBeVisible();
  const after = await refreshToken(page);
  expect(after).toBeTruthy();
  expect(after).not.toEqual(before); // rotated

  // 3) More reloads after rotation still work (they reuse the valid access token instead of refreshing).
  for (let i = 0; i < 3; i++) await page.reload({ waitUntil: "commit" });
  await page.waitForLoadState("networkidle");
  await expect(heading).toBeVisible();
  expect(await refreshToken(page)).toEqual(after);
  await shot(page, "08-session-after-reloads");
});
