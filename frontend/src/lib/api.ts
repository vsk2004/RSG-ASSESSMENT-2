// Thin wrapper around the backend REST API. All requests go to /api (proxied by Vite in dev).
import type { AuditStatus, HistoryRow, Projection } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  } catch {
    throw new ApiError("network", "Cannot reach the backend. Is the API server running on port 8000?", 0);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = body?.error ?? {};
    throw new ApiError(err.code ?? "error", err.message ?? `Request failed (HTTP ${res.status})`, res.status);
  }
  return body as T;
}

export const api = {
  startAudit: (url: string, max_pages?: number, use_ai = true) =>
    request<{ audit_id: string }>("/api/audits", { method: "POST", body: JSON.stringify({ url, max_pages, use_ai }) }),
  getAudit: (id: string) => request<AuditStatus>(`/api/audits/${id}`),
  history: () => request<{ audits: HistoryRow[] }>("/api/audits"),
  projection: (id: string, issue_ids: string[]) =>
    request<Projection>(`/api/audits/${id}/projection`, { method: "POST", body: JSON.stringify({ issue_ids }) }),
  compare: (a: string, b: string) => request<any>(`/api/compare?a=${a}&b=${b}`),
  health: () => request<any>("/api/health"),
};
