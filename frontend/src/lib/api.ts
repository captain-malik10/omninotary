import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

/** Access token lives in memory only; refresh token in localStorage (one silent refresh on 401). */
let accessToken: string | null = null;
const REFRESH_KEY = "omninotary.refresh";

export const tokens = {
  get access() {
    return accessToken;
  },
  setAccess(t: string | null) {
    accessToken = t;
  },
  get refresh() {
    try {
      return localStorage.getItem(REFRESH_KEY);
    } catch {
      return null;
    }
  },
  setRefresh(t: string | null) {
    try {
      if (t) localStorage.setItem(REFRESH_KEY, t);
      else localStorage.removeItem(REFRESH_KEY);
    } catch {
      /* storage unavailable */
    }
  },
  clear() {
    accessToken = null;
    this.setRefresh(null);
  },
};

export const api = axios.create({ baseURL: "/api" });

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

let refreshing: Promise<string | null> | null = null;
let onSessionExpired: () => void = () => {};
export function setSessionExpiredHandler(fn: () => void) {
  onSessionExpired = fn;
}

export async function refreshAccess(): Promise<string | null> {
  const refresh = tokens.refresh;
  if (!refresh) return null;
  if (!refreshing) {
    refreshing = axios
      .post("/api/auth/refresh", { refresh })
      .then((r) => {
        tokens.setAccess(r.data.access);
        if (r.data.refresh) tokens.setRefresh(r.data.refresh);
        return r.data.access as string;
      })
      .catch(() => {
        tokens.clear();
        return null;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    const url = original?.url ?? "";
    if (error.response?.status === 401 && original && !original._retried && !url.includes("/auth/")) {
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
