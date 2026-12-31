import { AuthResponseSchema, ProblemDetailSchema } from "./schemas";
import type { z } from "zod";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
export const API_BASE_URL = RAW_BASE;

let accessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export class ApiError extends Error {
  readonly status: number;
  readonly title: string;

  constructor(status: number, title: string, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.title = title;
  }
}

async function parseError(resp: Response): Promise<ApiError> {
  try {
    const raw = await resp.json();
    const parsed = ProblemDetailSchema.safeParse(raw);
    if (parsed.success) {
      return new ApiError(
        resp.status,
        parsed.data.title ?? "Request Error",
        parsed.data.detail ?? `Request failed (${resp.status})`,
      );
    }
  } catch {
    // ignore non-JSON body
  }
  return new ApiError(resp.status, "Request Error", `Request failed with status ${resp.status}`);
}

export async function silentRefresh(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (!resp.ok) {
        accessToken = null;
        return null;
      }
      const data = AuthResponseSchema.parse(await resp.json());
      accessToken = data.access_token;
      return data.access_token;
    } catch {
      accessToken = null;
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export interface ApiRequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  skipAuth?: boolean;
  retryOn401?: boolean;
}

export async function apiRequest<T>(
  path: string,
  schema: z.ZodType<T, z.ZodTypeDef, unknown>,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { method = "GET", body, skipAuth = false, retryOn401 = true } = options;
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (!skipAuth && accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }

  const init: RequestInit = {
    method,
    headers,
    credentials: "include",
  };
  if (body !== undefined) {
    init.body = JSON.stringify(body);
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, init);

  if (resp.status === 401 && !skipAuth && retryOn401) {
    const newToken = await silentRefresh();
    if (newToken) {
      return apiRequest(path, schema, { method, body, skipAuth, retryOn401: false });
    }
  }

  if (!resp.ok) {
    throw await parseError(resp);
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  const json: unknown = await resp.json();
  return schema.parse(json);
}

export async function apiDelete(path: string): Promise<void> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }
  const resp = await fetch(`${API_BASE_URL}${path}`, {
    method: "DELETE",
    headers,
    credentials: "include",
  });
  if (resp.status === 401) {
    const newToken = await silentRefresh();
    if (newToken) {
      return apiDelete(path);
    }
  }
  if (!resp.ok && resp.status !== 204) {
    throw await parseError(resp);
  }
}
