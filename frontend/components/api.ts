import { useEffect, useState } from "react";

export type Role = "admin" | "reviewer" | "store";
export type ReviewStatus = "pending" | "published" | "rejected";
export type JobStatus = "queued" | "processing" | "succeeded" | "failed";

export interface Account { id: number; name: string; email: string; role: Role; enabled?: boolean }
export interface StoreOption { id: number; name: string; url: string }
export interface Session extends Account { stores: StoreOption[] }
export interface Store extends StoreOption {
  contact_number: string;
  allowed_ips: string[];
  enabled: boolean;
  created_at: string;
  access_ends_at: string | null;
  archived_at: string | null;
}
export interface Period { id: number; starts_at: string; ends_at: string }
export interface Key { id: number; prefix: string; created_at: string; revoked_at: string | null }
export interface StoreDetail extends Store { periods: Period[]; keys: Key[] }
export interface Product {
  id: number;
  version_id: number;
  external_id: string;
  name: string;
  category: string;
  photo_type: string;
  status: ReviewStatus;
  active: boolean;
  is_published: boolean;
  published_version_id: number | null;
  store_id: number;
  store_name: string;
  store_url: string;
  reject_note: string | null;
  created_at: string;
  image_url: string;
}
export interface ReviewDetail {
  version_id: number;
  external_id: string;
  name: string;
  store_name: string;
  category: string;
  photo_type: string;
  image_url: string;
  status: ReviewStatus;
  decisions: { version_id: number; decision: string; note: string; reviewer: string; time: string }[];
}
export interface Job {
  id: string;
  status: JobStatus;
  error: string | null;
  product_id: string;
  product_name: string;
  store_id: number;
  store_name: string;
  shopper_id: string;
  shopper_info: Record<string, string>;
  created_at: string;
  completed_at: string | null;
  inference_version: string | null;
  person_url: string;
  garment_url: string;
  result_url: string | null;
}
export interface DashboardData {
  products: number;
  active_products: number;
  stores: number;
  pending: number;
  by_store: (Store & { active_products: number; shoppers: number })[];
  expiring: { id: number; name: string; ends_at: string }[];
}
export interface PageData<T> { items: T[]; total: number; page: number; page_size: number }

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch("/api" + path, { cache: "no-store", ...options });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const message = Array.isArray(detail)
      ? detail.map((error) => error.loc?.slice(1).join(" ") + " " + error.msg).join(". ")
      : typeof detail === "string" ? detail : "The server could not complete this request.";
    throw new ApiError(response.status, message);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export function send<T>(path: string, data: unknown, method = "POST") {
  return api<T>(path, {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
}

export function query(values: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== "" && value !== undefined) params.set(key, String(value));
  }
  return params.toString();
}

export function useData<T>(path: string | null, version = 0) {
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string }>({
    path: null, data: null, error: "",
  });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setState({ path, data, error: "" }); })
      .catch((error: Error) => {
        if (!controller.signal.aborted) {
          const message = error instanceof ApiError && error.status === 401
            ? "Your session expired. Sign in again to continue."
            : error.message;
          setState({ path, data: null, error: message });
        }
      });
    return () => controller.abort();
  }, [path, version]);
  return state.path === path ? state : { data: null, error: "" };
}

export function dateLabel(value: string | null, time = false) {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", ...(time ? { timeStyle: "short" } : {}),
  }).format(new Date(value));
}

export function words(value: string) {
  return value.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
}
