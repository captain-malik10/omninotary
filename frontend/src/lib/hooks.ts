import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, fieldErrors, getList, getOne, toApiError, type Row } from "./api";

/** Shared, frequently changing resources are polled every LIVE_INTERVAL ms (paused while the tab is hidden —
 *  TanStack Query's refetchIntervalInBackground is false) and refetched on window focus. */
export const LIVE_INTERVAL = 20_000;
const LIVE_PREFIXES = [
  "/appointments", "/identity-checks", "/notarial-acts", "/journal-entries", "/matters", "/tasks", "/approvals",
  "/deadlines", "/documents", "/reports/overview", "/notifications", "/messages", "/portal/", "/invoices",
];
export const isLive = (path: string | null) => !!path && LIVE_PREFIXES.some((p) => path.startsWith(p));

export function useList<T = Row>(path: string | null, params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: () => getList<T>(path!, params),
    enabled: !!path,
    refetchInterval: isLive(path) ? LIVE_INTERVAL : false,
  });
}

export function useOne<T = Row>(path: string | null, params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: () => getOne<T>(path!, params),
    enabled: !!path,
    refetchInterval: isLive(path) ? LIVE_INTERVAL : false,
  });
}

/** Mutation with toast feedback and cache invalidation. 409 workflow errors are re-thrown for BlockedActionAlert.
 *  On success every API query is invalidated so the acting user sees the change instantly. */
export function useAction<TArgs = void, TRes = Row>(
  fn: (args: TArgs) => Promise<TRes>,
  opts: { success?: string | ((r: TRes) => string); invalidate?: QueryKey[]; silentCodes?: string[]; onSuccess?: (r: TRes) => void } = {},
) {
  const qc = useQueryClient();
  return useMutation<TRes, ApiError, TArgs>({
    mutationFn: async (a) => {
      try {
        return await fn(a);
      } catch (e) {
        throw toApiError(e);
      }
    },
    onSuccess: (r) => {
      if (opts.success) toast.success(typeof opts.success === "function" ? opts.success(r) : opts.success);
      (opts.invalidate ?? []).forEach((k) => qc.invalidateQueries({ queryKey: k }));
      qc.invalidateQueries({ predicate: (q) => typeof q.queryKey[0] === "string" });
      opts.onSuccess?.(r);
    },
    onError: (e) => {
      if (e.missing.length || opts.silentCodes?.includes(e.code)) return;
      const fe = fieldErrors(e);
      toast.error(fe.length ? fe.join(" · ") : e.message);
    },
  });
}

/** Most recent successful fetch among queries whose path starts with one of `prefixes`, re-rendered every second. */
export function useLastUpdated(prefixes: string[]) {
  const qc = useQueryClient();
  const compute = () => {
    let latest = 0;
    let fetching = false;
    qc.getQueryCache().getAll().forEach((q) => {
      const k = q.queryKey[0];
      if (typeof k === "string" && prefixes.some((p) => k.startsWith(p))) {
        latest = Math.max(latest, q.state.dataUpdatedAt);
        fetching = fetching || q.state.fetchStatus === "fetching";
      }
    });
    return { latest, fetching };
  };
  const [state, setState] = useState(compute);
  useEffect(() => {
    const tick = () => setState(compute());
    const unsub = qc.getQueryCache().subscribe(tick);
    const t = setInterval(tick, 1000);
    return () => { unsub(); clearInterval(t); };
  }, [qc, prefixes.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}
