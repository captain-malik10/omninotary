import { expect, test, type Page } from "@playwright/test";
import { login, shot } from "./helpers";

/** Main screens at phone (390px) and tablet (768px) width: no horizontal page overflow; sidebar is a drawer on phones. */
const SCREENS: { email: string; paths: string[] }[] = [
  { email: "admin@benadir.example.com", paths: ["/dashboard", "/calendar", "/clients", "/invoices", "/reports", "/settings"] },
  { email: "notary1@benadir.example.com", paths: ["/notary"] },
  { email: "lawyer1@benadir.example.com", paths: ["/lawyer", "/lawyer/reviews", "/templates"] },
  { email: "client.d@benadir.example.com", paths: ["/portal", "/portal/bookings", "/portal/documents", "/portal/invoices", "/portal/messages"] },
];

async function overflow(page: Page) {
  return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
}

for (const width of [390, 768]) {
  test(`no horizontal overflow at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 860 });
    const problems: string[] = [];
    for (const s of SCREENS) {
      await login(page, s.email);
      await page.waitForURL((u) => !u.pathname.startsWith("/login"));
      for (const p of s.paths) {
        await page.goto(p);
        await page.waitForLoadState("networkidle");
        const extra = await overflow(page);
        if (extra > 1) problems.push(`${p} overflows by ${extra}px`);
      }
    }
    await page.goto("/f/benadir");
    if ((await overflow(page)) > 1) problems.push("/f/benadir overflows");
    if (width === 390) {
      await login(page, "notary1@benadir.example.com", /\/notary$/);
      await expect(page.getByRole("button", { name: "Open menu" })).toBeVisible();
      await page.getByRole("button", { name: "Open menu" }).click();
      await expect(page.getByRole("dialog", { name: "Navigation" })).toBeVisible();
      await shot(page, "07-mobile-drawer");
      await page.getByRole("button", { name: "Close menu" }).click();
      await shot(page, "07-mobile-notary-cards");
    } else {
      await login(page, "lawyer1@benadir.example.com", /\/lawyer$/);
      await shot(page, "07-tablet-lawyer");
    }
    expect(problems, problems.join("\n")).toEqual([]);
  });
}
