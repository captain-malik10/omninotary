import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { login } from "./helpers";

/** WCAG 2.x A/AA scan with axe-core on the main screens; serious and critical violations must be zero. */
async function scan(page: Page, label: string) {
  await page.waitForLoadState("networkidle");
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .exclude(".recharts-wrapper") // SVG charts: decorative, data also shown in stat cards
    .exclude("[data-sonner-toaster]")
    .analyze();
  const bad = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const report = bad.map((v) => `${label}: [${v.impact}] ${v.id} — ${v.help} (${v.nodes.length}x) e.g. ${v.nodes[0]?.target}`);
  return report;
}

test("no serious/critical axe violations on the main screens", async ({ page }) => {
  const problems: string[] = [];
  await page.goto("/login");
  problems.push(...(await scan(page, "login")));
  await page.goto("/f/benadir");
  problems.push(...(await scan(page, "public directory")));

  await login(page, "admin@benadir.example.com", /\/dashboard$/);
  problems.push(...(await scan(page, "dashboard")));
  await login(page, "notary1@benadir.example.com", /\/notary$/);
  problems.push(...(await scan(page, "notary workbench")));
  await login(page, "lawyer1@benadir.example.com", /\/lawyer$/);
  problems.push(...(await scan(page, "lawyer workbench")));
  await login(page, "client.d@benadir.example.com", /\/portal$/);
  problems.push(...(await scan(page, "client portal")));

  expect(problems, problems.join("\n")).toEqual([]);
});
