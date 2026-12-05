import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** manage.py reset_demo --yes --reseed against backend/.env (the real database). */
export function reseed(label: string) {
  const backendDir = path.resolve(__dirname, "../../backend");
  const python = process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");
  const out = execFileSync(python, ["manage.py", "reset_demo", "--yes", "--reseed"], {
    cwd: backendDir,
    env: { ...process.env, ALLOW_DEMO_RESET: "True" },
    encoding: "utf-8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  const story = out.split("\n").filter((l) => l.startsWith("Story")).join(" | ");
  console.log(`[e2e ${label}] demo data reseeded. ${story}`);
}
