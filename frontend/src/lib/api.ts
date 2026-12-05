import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

/**
 * Token handling (DECISIONS D69 — supersedes D64):
 * - access token (30 min) in memory + sessionStorage, so a page reload does NOT need a refresh (no rotation on reload);
 * - refresh token in localStorage; refresh is single-flight and the NEW refresh token is persisted before the
 *   promise resolves, i.e. before any retried request can use it;
 * - if the refresh call is rejected (e.g. another tab or an interrupted reload already rotated it), we retry once
 *   with the latest stored refresh token before logging out.
 */
let accessToken: string | null = null;
const REFRESH_KEY = "omninotary.refresh";
const ACCESS_KEY = "omninotary.access";

function store(kind: "local" | "session", key: string, value?: string | null) {
  try {
    const s = kind === "local" ? localStorage : sessionStorage;
    if (value === undefined) return s.getItem(key);
    if (value) s.setItem(key, value);
    else s.removeItem(key);
  } catch {
    /* storage unavailable (private mode) */
  }
  return null;
}

/** Seconds until the JWT expires (negative = expired); null if unreadable. */
export function jwtSecondsLeft(token: string | null): number | null {
  if (!token) return null;
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return typeof payload.exp === "number" ? payload.exp - Date.now() / 1000 : null;
  } catch {
    return null;
  }
}

export const tokens = {
  get access() {
    if (!accessToken) accessToken = store("session", ACCESS_KEY);
    return accessToken;
  },
  setAccess(t: string | null) {
    accessToken = t;
    store("session", ACCESS_KEY, t);
  },
  get refresh() {
    return store("local", REFRESH_KEY);
  },
  setRefresh(t: string | null) {
    store("local", REFRESH_KEY, t);
  },
  /** A stored access token that is still valid for at least `margin` seconds. */
  validAccess(margin = 30) {
    const t = this.access;
    const left = jwtSecondsLeft(t);
    return t && left !== null && left > margin ? t : null;
  },
  clear() {
    accessToken = null;
    store("session", ACCESS_KEY, null);
    this.setRefresh(null);
  },
};

export const api = axios.create({ baseURL: "/api" });

api.interceptors.request.use((config) => {
  const t = tokens.access;
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

let refreshing: Promise<string | null> | null = null;
let onSessionExpired: () => void = () => {};
export function setSessionExpiredHandler(fn: () => void) {
  onSessionExpired = fn;
}

async function exchange(refresh: string): Promise<string> {
  const r = await axios.post("/api/auth/refresh", { refresh });
  // Persist the rotated refresh token FIRST, then the access token, then resolve.
  if (r.data.refresh) tokens.setRefresh(r.data.refresh);
  tokens.setAccess(r.data.access);
  return r.data.access as string;
}

/** Single-flight refresh with one retry using the latest stored refresh token. */
export function refreshAccess(): Promise<string | null> {
  if (refreshing) return refreshing;
  const used = tokens.refresh;
  if (!used) return Promise.resolve(null);
  refreshing = exchange(used)
    .catch(async (e: AxiosError) => {
      if (e.response?.status !== 401) throw e;
      await new Promise((res) => setTimeout(res, 300));
      const latest = tokens.refresh;
      if (latest && latest !== used) return exchange(latest);
      throw e;
    })
    .catch(() => {
      tokens.clear();
      return null;
    })
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

const NO_RETRY = /\/auth\/(login|refresh|logout|register|accept-invite|password-reset)/;

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    const url = original?.url ?? "";
    if (error.response?.status === 401 && original && !original._retried && !NO_RETRY.test(url)) {
      original._retried = true;
      const t = await refreshAccess();
      if (t) {
        original.headers.Authorization = `Bearer ${t}`;
        return api(original);
      }
      onSessionExpired();
    }
    return Promise.reject(error);
  },
);

// ---------------------------------------------------------------- errors
export interface MissingItem {
  code: string;
  message: string;
  [k: string]: unknown;
}
export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown> & { missing?: MissingItem[] };
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: ApiErrorBody["details"];
  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.status = status;
    this.code = body.code;
    this.details = body.details ?? {};
  }
  get missing(): MissingItem[] {
    return Array.isArray(this.details?.missing) ? this.details.missing : [];
  }
}

export function toApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  const ax = e as AxiosError<{ error?: ApiErrorBody }>;
  const body = ax?.response?.data?.error;
  if (body) return new ApiError(ax.response!.status, body);
  return new ApiError(ax?.response?.status ?? 0, {
    code: "network_error",
    message: ax?.message || "Network error — is the API running?",
    details: {},
  });
}

/** Human readable field errors from a validation_error details object. */
export function fieldErrors(err: ApiError): string[] {
  if (err.code !== "validation_error") return [];
  return Object.entries(err.details).flatMap(([k, v]) =>
    (Array.isArray(v) ? v : [v]).map((m) => (k === "non_field_errors" ? String(m) : `${k}: ${String(m)}`)),
  );
}

// ---------------------------------------------------------------- helpers
export type Row = Record<string, any>;
export interface Page<T = Row> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export async function getList<T = Row>(path: string, params: Record<string, unknown> = {}): Promise<T[]> {
  const r = await api.get<Page<T> | T[]>(path, { params: { page_size: 500, ...params } });
  return Array.isArray(r.data) ? r.data : r.data.results;
}

export async function getOne<T = Row>(path: string, params: Record<string, unknown> = {}): Promise<T> {
  return (await api.get<T>(path, { params })).data;
}

export async function post<T = Row>(path: string, body?: unknown): Promise<T> {
  try {
    return (await api.post<T>(path, body ?? {})).data;
  } catch (e) {
    throw toApiError(e);
  }
}

export async function patch<T = Row>(path: string, body: unknown): Promise<T> {
  try {
    return (await api.patch<T>(path, body)).data;
  } catch (e) {
    throw toApiError(e);
  }
}

export async function del(path: string): Promise<void> {
  try {
    await api.delete(path);
  } catch (e) {
    throw toApiError(e);
  }
}

export async function upload<T = Row>(path: string, fields: Record<string, unknown>): Promise<T> {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => {
    if (v === undefined || v === null || v === "") return;
    if (Array.isArray(v)) v.forEach((x) => fd.append(k, x as Blob | string));
    else fd.append(k, v instanceof Blob ? v : String(v));
  });
  try {
    return (await api.post<T>(path, fd)).data;
  } catch (e) {
    throw toApiError(e);
  }
}

/** Fetches a short-lived signed URL and opens it (preview inline or download). */
export async function openDocument(path: string, disposition: "inline" | "attachment" = "attachment") {
  const r = await getOne<{ url: string }>(path, { disposition });
  window.open(r.url, "_blank", "noopener");
}

export async function downloadBlob(path: string, filename: string, params: Record<string, unknown> = {}) {
  const r = await api.get(path, { params, responseType: "blob" });
  const url = URL.createObjectURL(r.data as Blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
