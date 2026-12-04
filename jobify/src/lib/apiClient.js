import { env } from "../config/env.js";
import { isAnalyticsEnabled, isCandidatePage } from "./analytics.js";

/**
 * Thin fetch wrapper for the Jingalala backend. Services call this instead of fetch().
 *
 * - Attaches the session JWT:  Authorization: Bearer <token>
 * - Errors are normalised to ApiError { status, code, message } (backend shape: { error: { code, message } })
 * - Supports AbortSignal and a default timeout
 *
 * The token getter is registered once by AppProvider via setTokenGetter(getToken).
 */
export class ApiError extends Error {
  constructor(status, code, message, retryAfter) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter; // seconds the server asks us to wait (503 BUSY, 429), when it says
  }
}

// error.retryAfterSeconds in the body, else the Retry-After header; undefined when neither is a positive number.
const retryAfterOf = (res, data) => {
  const n = Number(data?.error?.retryAfterSeconds ?? res.headers.get("Retry-After"));
  return Number.isFinite(n) && n > 0 ? n : undefined;
};

let getToken = async () => null;
export const setTokenGetter = (fn) => { getToken = fn; };

// What to do when the server refuses the session token (401). Registered once by AppProvider. Called with attempt 1 to ask for a
// fresh session (return true to retry the request once) and with attempt 2 when the retry was refused too (the session is
// over: it signs out and goes to sign-in). Without a handler a 401 is just an ApiError, as before.
let onUnauthorized = null;
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

// Services call the backend only in the signed-in workspace (/app) with VITE_API_BASE_URL set.
// /demo must never call the API. AppProvider sets this on every render, so it is
// current before any page effect runs.
let liveMode = false;
export const setLiveMode = (on) => { liveMode = Boolean(on); };
export const isLive = () => liveMode && Boolean(env.apiBaseUrl);

const DEFAULT_TIMEOUT_MS = 15000;

export async function api(path, { method = "GET", query, body, signal, timeout = DEFAULT_TIMEOUT_MS, headers = {}, retried = false } = {}) {
  if (!env.apiBaseUrl) throw new ApiError(0, "api_not_configured", "VITE_API_BASE_URL is not set");

  const url = new URL(env.apiBaseUrl + path);
  Object.entries(query || {}).forEach(([k, v]) => {
    if (v === undefined || v === null || v === "") return;
    (Array.isArray(v) ? v : [v]).forEach((x) => url.searchParams.append(k, String(x)));
  });

  const timer = new AbortController();
  const timeoutId = setTimeout(() => timer.abort(), timeout);
  signal?.addEventListener("abort", () => timer.abort(), { once: true });

  try {
    const token = await getToken();
    const res = await fetch(url, {
      method,
      signal: timer.signal,
      headers: {
        Accept: "application/json",
        ...(body !== undefined && !(body instanceof FormData) && { "Content-Type": "application/json" }),
        ...(token && { Authorization: `Bearer ${token}` }),
        ...((!isAnalyticsEnabled() || isCandidatePage()) && { "X-Analytics-Disabled": "true" }),
        ...headers,
      },
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (res.status === 204) return null;
    const data = await res.json().catch(() => null);
    if (res.status === 401 && token && onUnauthorized) {
      const again = await onUnauthorized(retried ? 2 : 1);
      if (again && !retried) return api(path, { method, query, body, signal, timeout, headers, retried: true });
    }
    if (!res.ok) {
      throw new ApiError(res.status, data?.error?.code || "http_error", data?.error?.message || res.statusText, retryAfterOf(res, data));
    }
    return data;
  } finally {
    clearTimeout(timeoutId);
  }
}

/** GET a binary response (an image the signed-in user owns) as a Blob. Errors throw ApiError like api(). */
export async function apiBlob(path, { timeout = DEFAULT_TIMEOUT_MS } = {}) {
  if (!env.apiBaseUrl) throw new ApiError(0, "api_not_configured", "VITE_API_BASE_URL is not set");
  const timer = new AbortController();
  const timeoutId = setTimeout(() => timer.abort(), timeout);
  try {
    const token = await getToken();
    const res = await fetch(env.apiBaseUrl + path, {
      signal: timer.signal,
      headers: {
        ...(token && { Authorization: `Bearer ${token}` }),
        ...((!isAnalyticsEnabled() || isCandidatePage()) && { "X-Analytics-Disabled": "true" }),
      },
    });
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      throw new ApiError(res.status, data?.error?.code || "http_error", data?.error?.message || res.statusText, retryAfterOf(res, data));
    }
    return await res.blob();
  } finally {
    clearTimeout(timeoutId);
  }
}

/**
 * POST and read a text/event-stream response, calling onEvent(event, data) per SSE event.
 * Errors before the stream starts (401/402/404/422/503) throw ApiError like api().
 * No total timeout (replies can be long); abort with `signal` (fetch throws AbortError).
 */
export async function apiStream(path, { method = "POST", body, signal, onEvent } = {}) {
  if (!env.apiBaseUrl) throw new ApiError(0, "api_not_configured", "VITE_API_BASE_URL is not set");
  const token = await getToken();
  const res = await fetch(env.apiBaseUrl + path, {
    method,
    signal,
    headers: {
      Accept: "text/event-stream",
      "Content-Type": "application/json",
      ...(token && { Authorization: `Bearer ${token}` }),
      ...((!isAnalyticsEnabled() || isCandidatePage()) && { "X-Analytics-Disabled": "true" }),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    if (res.status === 401 && token && onUnauthorized) await onUnauthorized(2);   // a stream can't be replayed: end the session, the person starts again
    throw new ApiError(res.status, data?.error?.code || "http_error", data?.error?.message || res.statusText, retryAfterOf(res, data));
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  const emit = (block) => {
    let event = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
    }
    if (data.length) onEvent?.(event, JSON.parse(data.join("\n")));
  };
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      emit(buf.slice(0, i));
      buf = buf.slice(i + 2);
    }
  }
  if (buf.trim()) emit(buf);
}
