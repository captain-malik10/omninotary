/**
 * OmniNotary edge Worker (Cloudflare, DECISIONS D79).
 *
 * One public origin (https://<name>.<account>.workers.dev):
 *  - static React build (dist/) with SPA fallback is served by the Workers Assets binding (wrangler.toml);
 *  - /api/*, /admin/*, /static/* are proxied server-side to the Django backend on Render (API_ORIGIN);
 *  - scheduled() (cron in wrangler.toml) pings the backend every 10 minutes so Render does not sleep (D82).
 * The browser never talks to onrender.com, so there is no CORS and the SPA keeps using relative /api.
 *
 * Forwarding: method, headers and body are passed through. X-Forwarded-For is OVERWRITTEN with the visitor IP
 * (CF-Connecting-IP), so a client cannot prepend fake hops; X-Forwarded-Proto/Host carry the public scheme and host so
 * Django (USE_X_FORWARDED_HOST) builds absolute URLs on the workers.dev host. As a safety net, any absolute backend URL
 * left in a Location header or JSON body is rewritten to the public origin.
 */

interface Env {
  ASSETS: { fetch(request: Request): Promise<Response> };
  API_ORIGIN: string;
}

// Minimal Workers runtime types (no @cloudflare/workers-types dependency).
interface ScheduledController {
  cron: string;
  scheduledTime: number;
}
interface ExecutionContext {
  waitUntil(promise: Promise<unknown>): void;
}

const KEEPALIVE_PATH = "/api/public/benadir";
const KEEPALIVE_TIMEOUT_MS = 60_000; // a Render cold start takes up to ~1 minute

/** One keep-awake request; resolves to the HTTP status or an error string, never throws. */
async function pingOnce(url: string): Promise<number | string> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), KEEPALIVE_TIMEOUT_MS);
  try {
    const r = await fetch(url, { headers: { "user-agent": "omninotary-keepalive" }, signal: controller.signal });
    await r.body?.cancel();
    return r.status;
  } catch (e) {
    return e instanceof Error ? e.name : "error";
  } finally {
    clearTimeout(timer);
  }
}

/** Cron keep-awake (DECISIONS D82): GET the backend directly, one retry, log the outcome, never throw. */
export async function keepAwake(env: Env, cron = "manual"): Promise<void> {
  try {
    const url = `${env.API_ORIGIN}${KEEPALIVE_PATH}`;
    let status = await pingOnce(url);
    if (status !== 200) {
      console.log(`keepalive ${cron}: first attempt ${status}, retrying`);
      status = await pingOnce(url);
    }
    console.log(`keepalive ${cron}: ${url} -> ${status}`);
  } catch (e) {
    console.log(`keepalive ${cron}: unexpected ${e instanceof Error ? e.message : String(e)}`);
  }
}

const PROXY_PATHS = [/^\/api(\/|$)/, /^\/admin(\/|$)/, /^\/static\//];
const HOP_BY_HOP = ["connection", "keep-alive", "proxy-connection", "transfer-encoding", "upgrade", "te", "trailer"];

export function isProxied(pathname: string): boolean {
  return PROXY_PATHS.some((re) => re.test(pathname));
}

function errorResponse(status: number, code: string, message: string): Response {
  return new Response(JSON.stringify({ error: { code, message, details: {} } }), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });
}

async function proxy(request: Request, url: URL, env: Env): Promise<Response> {
  if (!env.API_ORIGIN) return errorResponse(500, "proxy_misconfigured", "API_ORIGIN is not set on the Worker.");
  const backend = new URL(env.API_ORIGIN);
  const target = new URL(url.pathname + url.search, backend);

  const headers = new Headers(request.headers);
  headers.delete("host");
  for (const h of HOP_BY_HOP) headers.delete(h);
  const visitor = request.headers.get("cf-connecting-ip");
  if (visitor) headers.set("x-forwarded-for", visitor);
  else headers.delete("x-forwarded-for");
  headers.set("x-forwarded-proto", url.protocol.replace(":", ""));
  headers.set("x-forwarded-host", url.host);

  const hasBody = !["GET", "HEAD"].includes(request.method);
  let upstream: Response;
  try {
    upstream = await fetch(target.toString(), {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      redirect: "manual",
    });
  } catch {
    return errorResponse(502, "backend_unreachable", "The API server is starting or unreachable. Try again shortly.");
  }

  const out = new Headers(upstream.headers);
  const location = out.get("location");
  if (location && location.startsWith(backend.origin)) {
    out.set("location", url.origin + location.slice(backend.origin.length));
  }

  const type = out.get("content-type") ?? "";
  if (type.includes("application/json") && request.method !== "HEAD" && upstream.body) {
    const text = await upstream.text();
    if (text.includes(backend.host)) {
      out.delete("content-length");
      return new Response(text.split(backend.origin).join(url.origin), {
        status: upstream.status,
        statusText: upstream.statusText,
        headers: out,
      });
    }
    return new Response(text, { status: upstream.status, statusText: upstream.statusText, headers: out });
  }
  return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: out });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    // Uploaded files are never public: only signed /api/files/<token> links serve them.
    if (/^\/media(\/|$)/.test(url.pathname)) return errorResponse(404, "not_found", "Not found.");
    if (isProxied(url.pathname)) return proxy(request, url, env);
    return env.ASSETS.fetch(request);
  },

  async scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    ctx.waitUntil(keepAwake(env, controller.cron));
  },
};
