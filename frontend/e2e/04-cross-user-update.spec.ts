import { expect, test } from "@playwright/test";
import { API, apiToken, auth, login, shot, uiDate } from "./helpers";

test("assistant confirms a client's booking → client portal shows it confirmed", async ({ page, request }) => {
  // Client B requests a booking (API) in a slot where both notaries are free
  const svc = (await (await request.get(`${API}/public/benadir/services`)).json()).find((s: { name: string }) => s.name.startsWith("Witnessing"));
  let slot: { start_at: string } | undefined;
  for (let i = 3; i < 14 && !slot; i++) {
    const day = new Date(Date.now() + i * 864e5).toISOString().slice(0, 10);
    const slots = (await (await request.get(`${API}/public/benadir/slots?service=${svc.id}&date=${day}`)).json()).slots;
    slot = slots.find((s: { available_notaries: number; start_at: string }) => s.available_notaries >= 2 && s.start_at.includes("T15:"));
  }
  expect(slot, "a free slot").toBeTruthy();
  const token = await apiToken(request, "client.b@benadir.example.com");
  const booked = await request.post(`${API}/portal/appointments`, { ...auth(token), data: { service: svc.id, start_at: slot!.start_at, notes: "e2e cross-user booking" } });
  expect(booked.status()).toBe(201);
  const when = uiDate(slot!.start_at);

  // Assistant confirms it in the UI
  await login(page, "assistant@benadir.example.com", /\/calendar$/);
  await page.goto("/notary");
  const row = page.getByRole("row", { name: new RegExp(`${when}.*Demo Client B`) });
  await row.getByRole("button", { name: "Confirm" }).click();
  const dlg = page.getByRole("dialog", { name: /Confirm — Demo Client B/ });
  await dlg.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText(/Appointment confirm done/)).toBeVisible();

  // Client portal shows it confirmed
  await login(page, "client.b@benadir.example.com", /\/portal$/);
  await page.goto("/portal/bookings");
  await page.waitForLoadState("networkidle");
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("row", { name: new RegExp(`${when}.*Confirmed`) })).toBeVisible();
  await shot(page, "04-client-sees-confirmed");
});
