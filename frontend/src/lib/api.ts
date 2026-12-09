"use client";

import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  status: number;
  details?: unknown;
  constructor(status: number, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function parse(res: Response) {
  const ct = res.headers.get("content-type") ?? "";
  const body = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    let msg = typeof body === "object" && body && "detail" in body ? String((body as { detail: unknown }).detail) : `Request failed (${res.status})`;
    const errors = typeof body === "object" && body && "errors" in body ? (body as { errors: { field: string; message: string }[] }).errors : undefined;
    if (errors?.length) msg += `: ${errors.map((e) => `${e.field} — ${e.message}`).join("; ")}`;
    if (res.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login") && !window.location.pathname.startsWith("/portal/accept")) {
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload intentionally resets client state after a session/workspace change
      window.location.assign("/login");
    }
    throw new ApiError(res.status, msg, body);
  }
  return body;
}

export const api = {
  get: async <T,>(path: string): Promise<T> => parse(await fetch(path, { credentials: "same-origin", cache: "no-store" })),
  post: async <T,>(path: string, data?: unknown): Promise<T> =>
    parse(await fetch(path, { method: "POST", credentials: "same-origin", headers: { "content-type": "application/json" }, body: data === undefined ? undefined : JSON.stringify(data) })),
  put: async <T,>(path: string, data?: unknown): Promise<T> =>
    parse(await fetch(path, { method: "PUT", credentials: "same-origin", headers: { "content-type": "application/json" }, body: JSON.stringify(data ?? {}) })),
  patch: async <T,>(path: string, data?: unknown): Promise<T> =>
    parse(await fetch(path, { method: "PATCH", credentials: "same-origin", headers: { "content-type": "application/json" }, body: JSON.stringify(data ?? {}) })),
  del: async <T,>(path: string): Promise<T> => parse(await fetch(path, { method: "DELETE", credentials: "same-origin" })),
  upload: async <T,>(path: string, form: FormData): Promise<T> => parse(await fetch(path, { method: "POST", credentials: "same-origin", body: form })),
};

export function useApi<T>(path: string | null) {
  const [nonce, setNonce] = useState(0);
  const key = path ? `${path}#${nonce}` : null;
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string | null }>({ key: null, data: null, error: null });

  useEffect(() => {
    if (!path) return;
    let alive = true;
    api.get<T>(path).then(
      (d) => {
        if (alive) setState({ key, data: d, error: null });
      },
      (e) => {
        if (alive) setState((s) => ({ key, data: s.data, error: e instanceof Error ? e.message : String(e) }));
      }
    );
    return () => {
      alive = false;
    };
  }, [path, key]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const setData = useCallback((d: T | null) => setState((s) => ({ ...s, data: d })), []);
  return { data: state.data, error: state.error, loading: !!path && state.key !== key, reload, setData };
}

export function download(path: string) {
  const a = document.createElement("a");
  a.href = path;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}
