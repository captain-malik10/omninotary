import { expect, type APIRequestContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export const PASSWORD = "Demo@12345";
export const SHOTS = path.resolve(__dirname, "../../docs/screenshots/e2e");
export const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? "8000"}/api`;

export async function login(page: Page, email: string, expectedPath?: RegExp) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  if (expectedPath) await expect(page).toHaveURL(expectedPath);
}

export async function shot(page: Page, name: string) {
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.waitForTimeout(400); // let charts/toasts settle
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

export async function apiToken(request: APIRequestContext, email: string) {
  const r = await request.post(`${API}/auth/login`, { data: { email, password: PASSWORD } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).access as string;
}

export const auth = (token: string) => ({ headers: { Authorization: `Bearer ${token}` } });

/** "dd MMM yyyy, HH:mm" exactly as the UI renders it (Africa/Mogadishu), from an ISO string with +03:00 offset. */
export function uiDate(iso: string) {
  const d = new Date(iso);
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Africa/Mogadishu", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${get("day")} ${MONTHS[Number(get("month")) - 1]} ${get("year")}, ${get("hour")}:${get("minute")}`;
}
