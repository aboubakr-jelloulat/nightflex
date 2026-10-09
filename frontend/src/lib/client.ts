import type { TokenResponse } from '../modules/auth/api';

interface Tokens {
  accessToken: string | null;
  refreshToken: string | null;
}

/*
  It forces http://localhost:8008 to enforce a same-origin policy
  to avoid CORS issues when the frontend is served from a different port during development.
  so can't any one to change the config send the token to any other origin, it will be blocked by the browser.

 */
export const API_BASE_URL = window.location.origin;
const AUTH_API = '/api/v1/auth';


export function apiUrl(path: string): string {
  if (!/^\/api\/v1(?:\/|$)/.test(path)) {
    throw new Error('API requests must use a versioned Traefik route');
  }
  const url = new URL(path, API_BASE_URL);
  if (url.origin !== API_BASE_URL) {
    throw new Error('API requests must remain same-origin');
  }
  return url.href;
}

let getTokens: () => Tokens = () => ({ accessToken: null, refreshToken: null });
let notifyTokensRefreshed: (tokens: TokenResponse) => void = () => undefined;
let notifyAuthenticationInvalid: () => void = () => undefined;

let refreshPromise: Promise<TokenResponse> | null = null;

let currentStreamAccessToken: string | null = null;
let streamWorkerListenerInstalled = false;

function publishStreamAccessToken(): void {
  if (!('serviceWorker' in navigator)) return;
  void navigator.serviceWorker.ready.then((registration) => {
    (navigator.serviceWorker.controller ?? registration.active)?.postMessage({
      type: 'NIGHTFLEX_STREAM_TOKEN_UPDATE',
      accessToken: currentStreamAccessToken,
    });
  }).catch(() => undefined);
}

/**
 * Delivers the token to the controlling worker and waits for its acknowledgement.
 * Watch uses this just before it creates a native media request, which closes
 * the activation race that can occur immediately after sign-in or a reload.
 */
export async function authorizeStreamWorker(): Promise<void> {
  if (!('serviceWorker' in navigator)) throw new Error('STREAM_AUTH_UNSUPPORTED');
  if (!currentStreamAccessToken) throw new Error('STREAM_AUTH_UNAVAILABLE');
  const registration = await Promise.race<ServiceWorkerRegistration | null>([
    navigator.serviceWorker.ready,
    new Promise((resolve) => window.setTimeout(() => resolve(null), 2500)),
  ]);
  const worker = navigator.serviceWorker.controller ?? registration?.active;
  if (!worker) throw new Error('STREAM_AUTH_UNAVAILABLE');

  await new Promise<void>((resolve, reject) => {
    const channel = new MessageChannel();
    const timer = window.setTimeout(() => reject(new Error('STREAM_AUTH_UNAVAILABLE')), 1500);
    channel.port1.onmessage = (event) => {
      window.clearTimeout(timer);
      if (event.data?.type === 'NIGHTFLEX_STREAM_TOKEN_ACK') resolve();
      else reject(new Error('STREAM_AUTH_UNAVAILABLE'));
    };
    worker.postMessage({
      type: 'NIGHTFLEX_STREAM_TOKEN_UPDATE',
      accessToken: currentStreamAccessToken,
    }, [channel.port2]);
  });
}

/**
 * A video element cannot set Authorization itself. The same-origin service
 * worker asks the active page for this in-memory token only when it handles a
 * stream request; it never persists or returns the token to another origin.
 */
export function setStreamAccessToken(accessToken: string | null): void {
  currentStreamAccessToken = accessToken;
  if (!('serviceWorker' in navigator)) return;
  publishStreamAccessToken();
  if (streamWorkerListenerInstalled) return;
  streamWorkerListenerInstalled = true;
  navigator.serviceWorker.addEventListener('message', (event) => {
    if (event.source !== navigator.serviceWorker.controller) return;
    const data = event.data as { type?: string; requestId?: string } | null;
    if (data?.type === 'NIGHTFLEX_STREAM_TOKEN_REQUEST' && data.requestId) {
      event.source?.postMessage({
        type: 'NIGHTFLEX_STREAM_TOKEN_RESPONSE',
        requestId: data.requestId,
        accessToken: currentStreamAccessToken,
      });
    }
  });
  void navigator.serviceWorker.register('/stream-auth-worker.js').catch(() => {
    // API fetches still work; the Watch page provides a clear stream error.
  });
}

export async function waitForStreamAuthorization(): Promise<void> {
  if (!('serviceWorker' in navigator)) throw new Error('STREAM_AUTH_UNSUPPORTED');
  const registration = await Promise.race<ServiceWorkerRegistration | null>([
    navigator.serviceWorker.ready,
    new Promise((resolve) => window.setTimeout(() => resolve(null), 2500)),
  ]);
  if (!registration || !navigator.serviceWorker.controller) {
    throw new Error('STREAM_AUTH_UNAVAILABLE');
  }
}

export function setAuthClientHandlers(handlers: {
  getTokens: () => Tokens;
  onTokensRefreshed: (tokens: TokenResponse) => void;
  onAuthenticationInvalid?: () => void;
}) {
  getTokens = handlers.getTokens;
  notifyTokensRefreshed = handlers.onTokensRefreshed;
  notifyAuthenticationInvalid = handlers.onAuthenticationInvalid ?? (() => undefined);
}

async function callRefreshOnce(refreshToken: string): Promise<TokenResponse> {
  const response = await fetch(apiUrl(`${AUTH_API}/refresh`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) {
    throw new RefreshError(response.status, 'Refresh failed');
  }
  return response.json();
}

function callRefresh(refreshToken: string): Promise<TokenResponse> {
  if (!refreshPromise) {
    refreshPromise = callRefreshOnce(refreshToken).finally(() => {
      // Coalesce only concurrent refreshes. A later expiry must never reuse
      // an earlier access token response.
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function withAuthorization(init: RequestInit, accessToken: string | null): RequestInit {
  const headers = new Headers(init.headers ?? {});
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }
  return { ...init, headers };
}

export class RefreshError extends Error {
  status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'RefreshError';
    this.status = status;
  }
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
  }
}

/*
  return access token and refresh token from the memory storage(useState)

  add authorization header to the request if access token is available

  call refresh endpoint to get new access token if the access token is expired and refresh token is available

  call fetch to get the response from the api endpoint and return the response

 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const { accessToken, refreshToken } = getTokens();
  const url = apiUrl(path);
  let response = await fetch(url, withAuthorization(init, accessToken));

  if (response.status !== 401 || !refreshToken) {
    return response;
  }

  let refreshed: TokenResponse;
  try {
    refreshed = await callRefresh(refreshToken); // refresh the access token using the refresh token
  } catch (error) {
    notifyAuthenticationInvalid();
    throw error;
  }
  notifyTokensRefreshed(refreshed);
  response = await fetch(
    url,
    withAuthorization(init, refreshed.access_token),
  );
  if (response.status === 401) {
    notifyAuthenticationInvalid();
  }
  return response;
}

// apiJson set the content type to application/json if the body is present and the content type is not set 
export async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers ?? {});
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await apiFetch(path, {
    ...init,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    let detail = 'Request failed';
    try {
      const error = await response.json();
      if (error?.detail) {
        detail = typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail);
      }
    } catch {
      detail = `Request failed (${response.status})`;
    }
    throw new ApiError(response.status, detail);
  }

  return response.json();
}

export async function apiSend<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiFetch(path, init);

  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    let detail = 'Request failed';
    try {
      const error = await response.json();
      if (error?.detail) {
        detail = typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail);
      }
    } catch {
      detail = `Request failed (${response.status})`;
    }
    throw new ApiError(response.status, detail);
  }

  return response.json();
}
