/** Thin fetch client. Holds the access token in memory and the refresh token in
 * localStorage; on 401 it rotates the refresh token once and retries. */

const BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "") + "/api/v1";
const REFRESH_KEY = "playops.refresh";

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onLogout: (() => void) | null = null;

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, message: string, code = "error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export const tokens = {
  set(access: string, refresh: string) {
    accessToken = access;
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    accessToken = null;
    localStorage.removeItem(REFRESH_KEY);
  },
  refresh: () => localStorage.getItem(REFRESH_KEY),
  access: () => accessToken,
  onLogout(cb: () => void) {
    onLogout = cb;
  },
};

async function doRefresh(): Promise<boolean> {
  const rt = tokens.refresh();
  if (!rt) return false;
  try {
    const r = await fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: rt }),
    });
    if (!r.ok) return false;
    const j = await r.json();
    tokens.set(j.access_token, j.refresh_token);
    return true;
  } catch {
    return false;
  }
}

export function refreshSession(): Promise<boolean> {
  if (!refreshing) refreshing = doRefresh().finally(() => (refreshing = null));
  return refreshing;
}

function parseError(status: number, body: any): ApiError {
  const d = body?.detail;
  if (d && typeof d === "object" && !Array.isArray(d)) return new ApiError(status, d.message ?? "Terjadi kesalahan", d.code);
  if (Array.isArray(d)) {
    const first = d[0];
    const field = Array.isArray(first?.loc) ? first.loc.slice(1).join(".") : "";
    return new ApiError(status, `${field ? field + ": " : ""}${first?.msg ?? "Data tidak valid"}`, "validation");
  }
  if (typeof d === "string") return new ApiError(status, d);
  return new ApiError(status, status >= 500 ? "Server sedang bermasalah, coba lagi" : "Terjadi kesalahan");
}

type Opts = { method?: string; body?: unknown; form?: FormData; reason?: string; raw?: boolean; params?: Record<string, unknown> };

export function qs(params?: Record<string, unknown>): string {
  if (!params) return "";
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "" || v === false) continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export async function request<T = any>(path: string, opts: Opts = {}, retried = false): Promise<T> {
  const headers: Record<string, string> = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.reason) headers["X-Change-Reason"] = encodeURIComponent(opts.reason);
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}${qs(opts.params)}`, {
      method: opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET"),
      headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "Tidak dapat terhubung ke server. Periksa koneksi internet.", "network");
  }
  if (res.status === 401 && !retried && !path.startsWith("/auth/login")) {
    if (await refreshSession()) return request<T>(path, opts, true);
    tokens.clear();
    onLogout?.();
  }
  if (!res.ok) {
    let body: any = null;
    try {
      body = await res.json();
    } catch {
      /* empty */
    }
    throw parseError(res.status, body);
  }
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  get: <T = any>(path: string, params?: Record<string, unknown>) => request<T>(path, { params }),
  post: <T = any>(path: string, body?: unknown, reason?: string) => request<T>(path, { method: "POST", body: body ?? {}, reason }),
  put: <T = any>(path: string, body: unknown, reason?: string) => request<T>(path, { method: "PUT", body, reason }),
  patch: <T = any>(path: string, body: unknown, reason?: string) => request<T>(path, { method: "PATCH", body, reason }),
  del: <T = any>(path: string, reason?: string) => request<T>(path, { method: "DELETE", reason }),
  upload: <T = any>(path: string, form: FormData) => request<T>(path, { method: "POST", form }),
};

/** Download a binary (export / attachment) with auth and save it. */
export async function download(path: string, params?: Record<string, unknown>, fallbackName = "download") {
  const res = await request<Response>(path, { params, raw: true });
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") ?? "";
  const m = /filename="?([^";]+)"?/.exec(cd);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = m?.[1] ?? fallbackName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export async function openBlob(path: string) {
  const res = await request<Response>(path, { raw: true });
  const url = URL.createObjectURL(await res.blob());
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function wsUrl(): string | null {
  if (!accessToken) return null;
  const base = import.meta.env.VITE_API_URL || window.location.origin;
  return base.replace(/^http/, "ws").replace(/\/$/, "") + `/api/v1/ws?token=${encodeURIComponent(accessToken)}`;
}
