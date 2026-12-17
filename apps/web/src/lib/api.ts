export function getApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_URL ?? "").trim();
  if (configured === "same-origin" || configured === "/") {
    return "";
  }
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    const isPrivateHost =
      host === "localhost" ||
      host === "127.0.0.1" ||
      host.startsWith("192.168.") ||
      host.startsWith("10.") ||
      /^172\.(1[6-9]|2\d|3[01])\./.test(host);

    if (!configured) {
      return isPrivateHost ? `http://${host}:8000` : "";
    }
    try {
      const parsed = new URL(configured);
      if (
        (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") &&
        host !== "localhost" &&
        host !== "127.0.0.1"
      ) {
        if (isPrivateHost) {
          parsed.hostname = host;
          return parsed.toString().replace(/\/$/, "");
        }
        return "";
      }
    } catch {
      // fall through
    }
  }
  return configured || "http://localhost:8000";
}

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "";

export class ApiClientError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(message: string, status: number, code = "api_error", details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string> | undefined),
  };

  const res = await fetch(url, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code = `http_${res.status}`;
    let details: unknown;
    try {
      const data = await res.json();
      if (data?.error) {
        message = data.error.message || message;
        code = data.error.code || code;
        details = data.error.details;
      } else if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : message;
      }
    } catch {
      // Non-JSON error body
    }
    throw new ApiClientError(message, res.status, code, details);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string, init?: RequestInit) =>
    request<T>(path, { ...init, method: "GET" }),
  post: <T>(path: string, body?: unknown, init?: RequestInit) =>
    request<T>(path, {
      ...init,
      method: "POST",
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    }),
  patch: <T>(path: string, body?: unknown, init?: RequestInit) =>
    request<T>(path, {
      ...init,
      method: "PATCH",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  put: <T>(path: string, body?: unknown, init?: RequestInit) =>
    request<T>(path, {
      ...init,
      method: "PUT",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  delete: <T>(path: string, init?: RequestInit) =>
    request<T>(path, { ...init, method: "DELETE" }),
};

export interface PublicPlan {
  id: string;
  code: string;
  name: string;
  monthly_price_cents: number;
  annual_price_cents: number;
  currency: string;
  max_events: number;
  max_storage_bytes: number;
  max_photos_per_event: number;
  max_collaborators: number;
  custom_branding_enabled: boolean;
  priority_processing_enabled: boolean;
  features: string[];
}
