import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import type { MasterItem, Page, Priority, StatusDef, UserRef } from "./types";
import { useToast } from "@/components/Toast";

const STALE = 5 * 60_000;

export function useMaster<T = MasterItem>(path: string, includeInactive = false) {
  return useQuery({
    queryKey: ["master", path, includeInactive],
    queryFn: () => api.get<T[]>(`/master/${path}`, { include_inactive: includeInactive }),
    staleTime: STALE,
  });
}
export const useStatuses = (module: string) => {
  const q = useMaster<StatusDef>("statuses");
  return { ...q, data: q.data?.filter((s) => s.module === module) };
};
export const usePriorities = () => useMaster<Priority>("priorities");

export function useUsers() {
  return useQuery({
    queryKey: ["users-lookup"],
    queryFn: () => api.get<(UserRef & { department_id: string | null })[]>("/users/lookup"),
    staleTime: STALE,
  });
}

export function nameOf(list: { id: string; name?: string; full_name?: string }[] | undefined, id?: string | null) {
  if (!id) return "—";
  const x = list?.find((i) => i.id === id);
  return x ? (x.name ?? x.full_name ?? "—") : "—";
}

export function usePaged<T>(key: QueryKey, path: string, params: Record<string, unknown>, enabled = true) {
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: [...key, params, page],
    queryFn: () => api.get<Page<T>>(path, { ...params, page, size: 25 }),
    enabled,
    placeholderData: (prev) => prev,
  });
  return { ...q, page, setPage };
}

/** Mutation that toasts success/error and invalidates query prefixes. */
export function useAction<TVars = void, TRes = any>(fn: (v: TVars) => Promise<TRes>, opts: { success?: string; invalidate?: QueryKey[]; onSuccess?: (r: TRes) => void } = {}) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      opts.invalidate?.forEach((k) => qc.invalidateQueries({ queryKey: k }));
      if (opts.success) toast.success(opts.success);
      opts.onSuccess?.(r);
    },
    onError: (e: Error) => toast.error(e.message),
  });
}
