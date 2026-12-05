/**
 * Records a 2-4 minute demo video of the live app with Playwright (one page in one context = one continuous video).
 *
 *   node scripts/record_demo_video.cjs [baseUrl]
 *   env FFMPEG=<path to ffmpeg.exe>  -> also converts to docs/demo/OmniNotary-Demo.mp4 (H.264, yuv420p, 1080p)
 *
 * baseUrl defaults to logs/public_url.txt. Uses the accounts and stories from docs/DEMO_ACCOUNTS.md; reset the demo
 * data first (manage.py reset_demo --yes --reseed) so Story A and Story B start clean.
 * The video shows a fake cursor and a caption bar (injected only in this recording session, not part of the app).
 */
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const { createRequire } = require("module");

const ROOT = path.resolve(__dirname, "..");
const req = createRequire(path.join(ROOT, "frontend", "package.json"));
const { chromium } = req("@playwright/test");

const BASE = (process.argv[2] || fs.readFileSync(path.join(ROOT, "logs", "public_url.txt"), "utf8")).trim().replace(/\/$/, "");
const OUT_DIR = path.join(ROOT, "docs", "demo");
const RAW_DIR = path.join(OUT_DIR, "raw");
const MP4 = path.join(OUT_DIR, "OmniNotary-Demo.mp4");
const PASSWORD = "Demo@12345";
const PDF = Buffer.from("%PDF-1.4\n% Original deed (synthetic demo document)\n%%EOF\n");

/* ------------------------------------------------------------------ overlay (caption, cursor, popups, errors) */
const INIT = () => {
  const install = () => {
    if (document.getElementById("__demo_caption")) return;
    const cap = document.createElement("div");
    cap.id = "__demo_caption";
    Object.assign(cap.style, {
      position: "fixed", left: "0", right: "0", bottom: "0", zIndex: "2147483646", padding: "18px 32px",
      background: "rgba(6,11,20,0.86)", color: "#fff", font: "600 28px/1.35 Inter, Segoe UI, Arial, sans-serif",
      textAlign: "center", borderTop: "4px solid #00AEFF", pointerEvents: "none", letterSpacing: "0.2px",
    });
    cap.textContent = sessionStorage.getItem("__demoCaption") || "";
    cap.style.display = cap.textContent ? "block" : "none";
    document.body.appendChild(cap);

    const cur = document.createElement("div");
    cur.id = "__demo_cursor";
    Object.assign(cur.style, {
      position: "fixed", width: "22px", height: "22px", borderRadius: "50%", zIndex: "2147483647",
      background: "rgba(0,174,255,0.35)", border: "3px solid #00AEFF", pointerEvents: "none",
      transform: "translate(-50%,-50%)", left: "-100px", top: "-100px", transition: "transform 0.08s",
    });
    document.body.appendChild(cur);
    document.addEventListener("mousemove", (e) => { cur.style.left = e.clientX + "px"; cur.style.top = e.clientY + "px"; }, true);
    document.addEventListener("mousedown", () => { cur.style.transform = "translate(-50%,-50%) scale(0.7)"; }, true);
    document.addEventListener("mouseup", () => { cur.style.transform = "translate(-50%,-50%) scale(1)"; }, true);

    // record error toasts (sonner) so the script can fail the run if any appear
    window.__demoErrors = window.__demoErrors || [];
    new MutationObserver(() => {
      document.querySelectorAll('[data-sonner-toast][data-type="error"]').forEach((t) => {
        if (!t.__seen) { t.__seen = true; window.__demoErrors.push(t.textContent); }
      });
    }).observe(document.body, { childList: true, subtree: true });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", install);
  else install();

  // Keep ONE page (one video): show signed preview/download links on screen instead of opening a new tab.
  window.open = (url) => {
    const note = document.createElement("div");
    Object.assign(note.style, {
      position: "fixed", top: "90px", right: "24px", zIndex: "2147483645", maxWidth: "760px", padding: "16px 20px",
      background: "#ecfdf5", border: "2px solid #10b981", borderRadius: "12px", color: "#064e3b",
      font: "500 18px/1.4 Inter, Segoe UI, Arial, sans-serif", boxShadow: "0 10px 30px rgba(0,0,0,0.15)", wordBreak: "break-all",
    });
    note.innerHTML = "<b>Signed download link (valid 5 minutes, bound to this user):</b><br>" + String(url).slice(0, 140) + "…";
    document.body.appendChild(note);
    setTimeout(() => note.remove(), 6500);
    return null;
  };
};

/* ------------------------------------------------------------------ helpers */
let page;
const failures = [];
const wait = (ms) => page.waitForTimeout(ms);

async function caption(text) {
  await page.evaluate((t) => {
    sessionStorage.setItem("__demoCaption", t);
    const c = document.getElementById("__demo_caption");
    if (c) { c.textContent = t; c.style.display = t ? "block" : "none"; }
  }, text);
}

async function moveTo(locator) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  if (box) await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 12 });
  await wait(150);
}

async function click(locator) {
  await locator.waitFor({ state: "visible", timeout: 30000 });
  await moveTo(locator);
  await locator.click();
}

async function type(locator, text) {
  await click(locator);
  await locator.fill("");
  await locator.pressSequentially(text, { delay: 28 });
}

async function step(name, fn) {
  const t0 = Date.now();
  try {
    await fn();
    const errs = await page.evaluate(() => (window.__demoErrors || []).splice(0));
    const blank = await page.evaluate(() => (document.body.innerText || "").trim().length < 20);
    if (errs.length) failures.push(`${name}: error toast(s): ${errs.join(" | ")}`);
    if (blank) failures.push(`${name}: blank screen`);
    console.log(`[${errs.length || blank ? "WARN" : " OK "}] ${name} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  } catch (e) {
    failures.push(`${name}: ${e.message.split("\n")[0]}`);
    console.log(`[FAIL] ${name}: ${e.message.split("\n")[0]}`);
    throw e;
  }
}

async function login(email, homeRe) {
  await page.goto(BASE + "/login", { waitUntil: "networkidle" });
  await type(page.getByLabel("Email"), email);
  await type(page.getByLabel("Password"), PASSWORD);
  await click(page.getByRole("button", { name: "Sign in" }));
  await page.waitForURL(homeRe, { timeout: 30000 });
  await page.waitForLoadState("networkidle");
}

async function dismissToasts() {
  // Toasts sit top-right over the user menu: close them like a user would before signing out.
  for (let i = 0; i < 6; i++) {
    const close = page.locator("[data-sonner-toast] button[data-close-button]").first();
    if (!(await close.isVisible().catch(() => false))) break;
    await close.click({ force: true }).catch(() => {});
    await wait(250);
  }
}

async function logout() {
  await dismissToasts();
  await click(page.locator('button[aria-haspopup="menu"]'));
  await wait(350);
  await click(page.getByRole("menuitem", { name: "Sign out" }));
  await page.waitForURL(/\/login$/, { timeout: 30000 });
  await wait(300);
}

async function sidebar(name) {
  await click(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }));
  await page.waitForLoadState("networkidle");
}

/* ------------------------------------------------------------------ the demo */
(async () => {
  fs.mkdirSync(RAW_DIR, { recursive: true });
  const browser = await chromium.launch({ headless: true, slowMo: 120 });
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    recordVideo: { dir: RAW_DIR, size: { width: 1920, height: 1080 } },
    timezoneId: "Africa/Mogadishu",
    locale: "en-US",
  });
  await context.addInitScript(INIT);
  page = await context.newPage();
  const started = Date.now();

  try {
    await step("Intro", async () => {
      await page.goto(BASE + "/", { waitUntil: "networkidle" });
      await caption("OmniNotary & Legal Services — Project 17 by Abdimalik Muse Rage (React + TypeScript, Django, PostgreSQL)");
      await wait(4500);
      await page.goto(BASE + "/f/benadir", { waitUntil: "networkidle" });
      await caption("Public service directory & appointment request — firm “Benadir Notary & Law Chambers”");
      await page.mouse.move(700, 500, { steps: 20 });
      await wait(3000);
    });

    await step("Firm admin", async () => {
      await caption("Firm admin signs in — multi-tenant platform with 6 roles");
      await login("admin@benadir.example.com", /\/dashboard$/);
      await caption("Firm admin dashboard: workload, revenue (TEST MODE), pending ID checks, overdue tasks, alerts");
      await wait(3500);
      await sidebar("Calendar");
      await caption("Calendar — double-booking blocked by a PostgreSQL exclusion constraint");
      await wait(2500);
      await sidebar("Matters");
      await caption("Legal matters across the firm — numbering MAT-2026-0001…");
      await wait(2500);
      await sidebar("Reports & audit");
      await caption("Reports & audit log — every state change is recorded and exportable as CSV");
      await wait(3000);
      await logout();
    });

    await step("Story A — notary", async () => {
      await caption("Story A — Notary Asha: complete an affidavit for Demo Client A");
      await login("notary1@benadir.example.com", /\/notary$/);
      await wait(1500);
      const openAct = async () => {
        await click(page.getByRole("tab", { name: "Notarial acts" }));
        await page.getByLabel("Status filter").selectOption("in_progress");
        await wait(800);
        await click(page.getByRole("row", { name: /Demo Client A/ }).first());
        await page.getByRole("dialog", { name: /Notarial act #/ }).waitFor();
      };
      await openAct();
      const drawer = page.getByRole("dialog", { name: /Notarial act #/ });
      await click(drawer.getByRole("button", { name: "Complete act" }));
      await drawer.getByRole("alert").filter({ hasText: "cannot be completed" }).waitFor();
      await caption("BLOCKED: identity check still pending and the original document is missing (server-side rule)");
      await wait(4500);
      await page.keyboard.press("Escape");

      await click(page.getByRole("tab", { name: "ID checks" }));
      await caption("Notary reviews the pending identity check and verifies it");
      await wait(1500);
      await click(page.getByRole("row", { name: /Demo Client A/ }).first().getByRole("button", { name: "Verify" }));
      await page.getByText(/Identity check verified/).waitFor();
      await wait(2000);

      await openAct();
      await caption("Upload the missing original document as evidence");
      await click(drawer.getByRole("button", { name: "Upload new evidence" }));
      const up = page.getByRole("dialog", { name: "Upload evidence for this act" });
      await up.locator('input[type="file"]').setInputFiles({ name: "original-deed.pdf", mimeType: "application/pdf", buffer: PDF });
      await wait(800);
      await click(up.getByRole("button", { name: "Upload" }));
      await page.getByText("Document uploaded").waitFor();
      await wait(1500);
      await click(drawer.getByRole("button", { name: "Complete act" }));
      const ok = drawer.getByRole("status").filter({ hasText: "Act completed" });
      await ok.waitFor();
      const nj = ((await ok.textContent()).match(/NJ-\d{4}-\d{6}/) || ["NJ-…"])[0];
      await caption(`Completed — journal reference ${nj}. Journal entries are append-only, enforced in the database`);
      await wait(4500);
      await page.keyboard.press("Escape");
      await click(page.getByRole("tab", { name: "Act journal" }));
      await caption("Act journal: read-only; corrections are new entries that supersede the original");
      await wait(3000);
      await logout();
    });

    await step("Story B — lawyer1 opens MAT-2026-0004 and tries to close MAT-2026-0005", async () => {
      await caption("Story B — Advocate Hodan (lawyer): open a matter after a clear conflict check");
      await login("lawyer1@benadir.example.com", /\/lawyer$/);
      await click(page.getByRole("row", { name: /MAT-2026-0004/ }));
      await page.getByRole("heading", { level: 1, name: /MAT-2026-0004/ }).waitFor();
      await wait(1500);
      await click(page.getByRole("button", { name: "Open matter" }));
      await page.getByText("Matter opened").waitFor();
      await caption("MAT-2026-0004 is now open (conflict check clear, responsible lawyer assigned)");
      await wait(3000);

      await page.goto(BASE + "/lawyer", { waitUntil: "networkidle" });
      await click(page.getByRole("row", { name: /MAT-2026-0005/ }));
      await page.getByRole("heading", { level: 1, name: /MAT-2026-0005/ }).waitFor();
      await click(page.getByRole("button", { name: "Close matter" }));
      await click(page.getByRole("dialog", { name: /Close MAT-2026-0005/ }).getByRole("button", { name: "Close matter" }));
      await page.getByRole("alert").filter({ hasText: "cannot be closed" }).waitFor();
      await caption("Workflow rules: no close without review + approval — 1 task in review, 1 approval pending");
      await wait(4500);
      await logout();
    });

    await step("Story B — lawyer2 approves", async () => {
      await caption("Senior Partner Omar approves the task review and the pending approval");
      await login("lawyer2@benadir.example.com", /\/lawyer$/);
      await page.goto(BASE + "/lawyer/reviews", { waitUntil: "networkidle" });
      await wait(1500);
      await click(page.getByRole("row", { name: /Prepare final agreement for signature/ }).getByRole("button", { name: "Approve" }));
      await page.getByText(/Task Done/i).waitFor();
      await wait(1200);
      await click(page.getByRole("row", { name: /Approve final distribution agreement/ }).getByRole("button", { name: "Approve" }));
      await page.getByText(/Approval approved/i).waitFor();
      await wait(2500);
      await logout();
    });

    await step("Story B — lawyer1 closes MAT-2026-0005", async () => {
      await login("lawyer1@benadir.example.com", /\/lawyer$/);
      await click(page.getByRole("row", { name: /MAT-2026-0005/ }));
      await page.getByRole("heading", { level: 1, name: /MAT-2026-0005/ }).waitFor();
      await click(page.getByRole("button", { name: "Close matter" }));
      const dlg = page.getByRole("dialog", { name: /Close MAT-2026-0005/ });
      await type(dlg.getByLabel(/Comment/), "Signed and delivered.");
      await click(dlg.getByRole("button", { name: "Close matter" }));
      await page.getByText("Matter closed").waitFor();
      await caption("MAT-2026-0005 closed after review + approval — Archive is now available");
      await wait(4000);
      await logout();
    });

    await step("Client portal", async () => {
      await caption("Client portal — Demo Client D (Kaah Trading Co.)");
      await login("client.d@benadir.example.com", /\/portal$/);
      await wait(3000);
      await sidebar("Documents");
      await caption("Clients only see their own data — downloads use a signed 5-minute link");
      await wait(1500);
      await click(page.getByRole("button", { name: /^Preview/ }).first());
      await wait(5000);
      await sidebar("Invoices");
      await caption("Invoices with TEST MODE payments and receipts — clients only see their own data");
      await wait(4000);
      await logout();
    });

    await step("API docs", async () => {
      await page.goto(BASE + "/api/docs/", { waitUntil: "networkidle" });
      await caption("Swagger /api/docs — 59 backend tests, 89% coverage, Playwright E2E, Ubuntu deploy included");
      await page.mouse.move(900, 600, { steps: 20 });
      await wait(3000);
      await page.mouse.wheel(0, 900);
      await wait(3500);
    });
  } finally {
    const video = page.video();
    await context.close();
    await browser.close();
    const raw = await video.path();
    console.log(`\nRecorded ${((Date.now() - started) / 1000).toFixed(0)} s of session -> ${raw}`);
    if (process.env.FFMPEG) {
      execFileSync(process.env.FFMPEG, [
        "-y", "-loglevel", "error", "-i", raw, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-vf", "scale=1920:1080", "-movflags", "+faststart", "-an", MP4,
      ], { stdio: "inherit" });
      console.log(`MP4: ${MP4}`);
    }
    if (failures.length) {
      console.log("\nFAILURES:\n - " + failures.join("\n - "));
      process.exitCode = 1;
    } else {
      console.log("\nALL STEPS SUCCEEDED");
    }
  }
})();
