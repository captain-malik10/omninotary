import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, fieldErrors, getList, getOne, toApiError, type Row } from "./api";

export function useList<T = Row>(path: string | null, params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: () => getList<T>(path!, params),
    enabled: !!path,
  });
}

export function useOne<T = Row>(path: string | null, params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: [path, params],
    queryFn: () => getOne<T>(path!, params),
    enabled: !!path,
  });
}

/** Mutation with toast feedback and cache invalidation. 409 workflow errors are re-thrown for BlockedActionAlert. */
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
