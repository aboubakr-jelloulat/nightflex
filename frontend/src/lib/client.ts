import type { TokenResponse } from '../modules/auth/api';

interface Tokens {
  accessToken: string | null;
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

let getTokens: () => Tokens = () => ({ accessToken: null });
let notifyTokensRefreshed: (tokens: TokenResponse) => void = () => undefined;
let notifyAuthenticationInvalid: () => void = () => undefined;
let notifySessionNotice: (message: string, logoutPending: boolean) => void = () => undefined;

const LOGOUT_KEY = 'nightflex:logout-pending';
const EPOCH_KEY = 'nightflex:session-epoch';
const REQUEST_MS = 30_000;
const LOCK_MS = 15_000;
let pendingLogout = false;
let refreshPromise: Promise<TokenResponse> | null = null;
let sessionGeneration = 0;

function stored(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
export function hasPendingLogout(): boolean {
  return pendingLogout || stored(LOGOUT_KEY) !== null;
}
// Startup optimization only; the server still validates the HttpOnly refresh cookie.
export function hasSessionHint(): boolean {
  try {
    return document.cookie.split(';').some(cookie => cookie.trim() === 'session_hint=1');
  } catch { return false; }
}
function changeEpoch(): void {
  try { localStorage.setItem(EPOCH_KEY, crypto.randomUUID()); } catch { /* Identity checks remain authoritative for retries. */ }
}
const sessionChannel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('nightflex:session');
sessionChannel?.addEventListener('message', (event) => {
  if (!['logout', 'logout-complete', 'session-changed'].includes(event.data?.type)) return;
  // A suspended tab can receive an old message after a newer sign-in completed.
  if (event.data.epoch !== stored(EPOCH_KEY)) return;
  invalidateSessionRequests();
  notifyAuthenticationInvalid();
  if (event.data.type === 'logout-complete') {
    pendingLogout = false;
    notifySessionNotice('', false);
    return;
  }
  const logout = event.data.type === 'logout';
  pendingLogout = logout;
  notifySessionNotice(logout ? 'Signing out. Retry if this does not complete.'
    : 'Your session changed in another tab. Reload your session to continue.', logout);
});

export function invalidateSessionRequests(): void {
  sessionGeneration += 1;
  refreshPromise = null;
}

async function withSessionLock<T>(operation: () => Promise<T>): Promise<T> {
  if (!navigator.locks) throw new Error('Session protection requires a supported browser and HTTPS (or localhost).');
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), LOCK_MS);
  try {
    return await navigator.locks.request('nightflex:session', { signal: controller.signal }, async () => {
      window.clearTimeout(timer);
      return operation();
    });
  } catch (error) {
    if (controller.signal.aborted) throw new Error('Another tab is updating your session. Please retry.');
    throw error;
  } finally { window.clearTimeout(timer); }
}

// Keep the deadline active through response-body consumption, not just response headers.
export async function boundedAuthRequest<T>(operation: (signal: AbortSignal) => Promise<T>, signal?: AbortSignal | null): Promise<T> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  if (signal?.aborted) abort();
  const timer = window.setTimeout(abort, REQUEST_MS);
  try {
    const result = await operation(controller.signal);
    if (controller.signal.aborted) throw new Error('Request cancelled');
    return result;
  }
  catch (error) {
    if (controller.signal.aborted) throw new Error('The authentication request timed out or was cancelled. Please retry.');
    throw error;
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

function identity(token: string): string | null {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const payload = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const claims = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')));
    return typeof claims.sub === 'string' && claims.sub.length > 0 ? claims.sub : null;
  } catch { return null; }
}
function validateTokens(tokens: unknown): asserts tokens is TokenResponse {
  if (!tokens || typeof tokens !== 'object' || !('access_token' in tokens) || !('token_type' in tokens)
      || typeof tokens.access_token !== 'string' || tokens.access_token.length > 8192
      || !identity(tokens.access_token) || tokens.token_type !== 'bearer') {
    throw new Error('Invalid authentication response');
  }
}
function requireSameAccount(original: string, replacement: string): void {
  if (!identity(original) || identity(original) !== identity(replacement)) {
    notifyAuthenticationInvalid();
    notifySessionNotice('Your account changed in another tab. Reload your session before trying again.', false);
    throw new Error('Session changed. Your action was not retried.');
  }
}
export function confirmAcceptedSession(tokens: TokenResponse): void {
  // Producers accept under the lock; a late component callback must never resurrect an old token.
  if (getTokens().accessToken !== tokens.access_token || hasPendingLogout()) throw new Error('Session changed. Please try again.');
}

async function finishLogout(): Promise<void> {
  await boundedAuthRequest(async (signal) => {
    const response = await fetch(apiUrl(`${AUTH_API}/logout`), {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
      headers: { 'X-Nightflex-Auth': '1' },
    });
    if (!response.ok) throw new ApiError(response.status, 'Logout was not confirmed. Please retry.');
  });
  try { localStorage.removeItem(LOGOUT_KEY); }
  catch { /* Server confirmed logout. A retained marker can safely retry this idempotent operation. */ }
  pendingLogout = false;
  sessionChannel?.postMessage({ type: 'logout-complete', epoch: stored(EPOCH_KEY) });
}

export async function logoutSession(): Promise<void> {
  pendingLogout = true;
  let durable = true;
  try { localStorage.setItem(LOGOUT_KEY, '1'); } catch { durable = false; }
  changeEpoch();
  invalidateSessionRequests();
  notifyAuthenticationInvalid();
  notifySessionNotice('', true);
  sessionChannel?.postMessage({ type: 'logout', epoch: stored(EPOCH_KEY) });
  try { await withSessionLock(finishLogout); }
  catch (error) {
    if (!durable) throw new Error('Logout was not confirmed and browser storage is unavailable. Keep this page open and retry; reloading may restore your session.');
    throw error;
  }
}

// Every response that creates/replaces a session is consumed and accepted while holding the lock.
export async function sessionRequest<T>(operation: () => Promise<T>, onSuccess?: (result: T) => void): Promise<T> {
  const generation = sessionGeneration;
  const epoch = stored(EPOCH_KEY);
  return withSessionLock(async () => {
    if (generation !== sessionGeneration || epoch !== stored(EPOCH_KEY)) throw new Error('Session changed. Please try again.');
    if (hasPendingLogout()) await finishLogout();
    const result = await operation();
    if (generation !== sessionGeneration || hasPendingLogout() || epoch !== stored(EPOCH_KEY)) {
      throw new Error('Session changed. Please try again.');
    }
    if (result && typeof result === 'object' && 'access_token' in result) {
      validateTokens(result);
      const tokens = result;
      invalidateSessionRequests();
      changeEpoch();
      notifyTokensRefreshed(tokens);
      sessionChannel?.postMessage({ type: 'session-changed', epoch: stored(EPOCH_KEY) });
    }
    // Cookie-changing callers can clear local state before another tab acquires the lock.
    onSuccess?.(result);
    return result;
  });
}

let currentStreamAccessToken: string | null = null;
let streamWorkerListenerInstalled = false;
let streamWorkerControllerListenerInstalled = false;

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
  if (!streamWorkerControllerListenerInstalled) {
    streamWorkerControllerListenerInstalled = true;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      // A newly activated worker has an empty in-memory token map. Republish
      // the current token before its first media Range request reaches it.
      if (currentStreamAccessToken) void authorizeStreamWorker().catch(() => undefined);
    });
  }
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
      return;
    }
    if (data?.type === 'NIGHTFLEX_STREAM_TOKEN_REFRESH_REQUEST' && data.requestId) {
      // Do not rotate the HttpOnly refresh cookie inside the worker.  The page
      // owns refreshSession(), so AuthContext receives the replacement token
      // and all normal API requests stay synchronized with media playback.
      void refreshSession()
        .then((tokens) => event.source?.postMessage({
          type: 'NIGHTFLEX_STREAM_TOKEN_REFRESH_RESPONSE',
          requestId: data.requestId,
          accessToken: tokens.access_token,
        }))
        .catch(() => event.source?.postMessage({
          type: 'NIGHTFLEX_STREAM_TOKEN_REFRESH_RESPONSE',
          requestId: data.requestId,
          accessToken: null,
        }));
    }
  });
  // ***** Register the service worker for stream authorization.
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
  onSessionNotice?: (message: string, logoutPending: boolean) => void;
}) {
  getTokens = handlers.getTokens;
  notifyTokensRefreshed = handlers.onTokensRefreshed;
  notifyAuthenticationInvalid = handlers.onAuthenticationInvalid ?? (() => undefined);
  notifySessionNotice = handlers.onSessionNotice ?? (() => undefined);
}

async function callRefreshOnce(): Promise<TokenResponse> {
  if (hasPendingLogout()) throw new Error('Logout is pending. Please retry logout first.');
  return boundedAuthRequest(async (signal) => {
    const response = await fetch(apiUrl(`${AUTH_API}/refresh`), {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
      headers: { 'X-Nightflex-Auth': '1' },
    });
    if (!response.ok) throw new RefreshError(response.status, 'Refresh failed');
    const tokens = await response.json() as TokenResponse;
    validateTokens(tokens);
    return tokens;
  });
}

async function refreshLocked(): Promise<TokenResponse> {
  const generation = sessionGeneration;
  const epoch = stored(EPOCH_KEY);
  const original = getTokens().accessToken;
  const tokens = await callRefreshOnce();
  if (generation !== sessionGeneration || hasPendingLogout() || epoch !== stored(EPOCH_KEY)) throw new Error('Session changed');
  if (original) requireSameAccount(original, tokens.access_token);
  notifyTokensRefreshed(tokens);
  return tokens;
}

export function refreshSession(): Promise<TokenResponse> {
  if (!refreshPromise) {
    const generation = sessionGeneration;
    const pending = withSessionLock(async () => {
      if (generation !== sessionGeneration) throw new Error('Session changed');
      return refreshLocked();
    }).finally(() => {
      if (refreshPromise === pending) refreshPromise = null;
    });
    refreshPromise = pending;
  }
  return refreshPromise;
}

// Recheck an existing browser session after recovery; never sign an anonymous browser in.
export async function reconcileRecoverySession(): Promise<void> {
  if (!getTokens().accessToken) return;
  const generation = sessionGeneration;
  try { await refreshSession(); }
  catch (error) {
    if (generation === sessionGeneration && error instanceof RefreshError && error.status === 401) {
      notifyAuthenticationInvalid();
      return;
    }
    throw error;
  }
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
  retryAfter?: number;
  code?: string;

  constructor(status: number, detail: string, retryAfter?: number, code?: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
    this.code = code;
  }
}

/**
 * Fetches data from the API endpoint.
 */
export function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  return authenticatedFetch(path, init);
}

export async function publicApiJson<T>(path: string): Promise<T> {
  const response = await fetch(apiUrl(path), { credentials: 'omit' });
  return parseResponse<T>(response);
}


/*
  get the access token from the getTokens function
  add authorization header to the request
  if the response is 401, try to refresh the token and retry the request
  if the response is still 401, notify the user that the authentication is Invalid
  
*/
async function authenticatedFetch(path: string, init: RequestInit = {}, lockHeld = false): Promise<Response> {

  const { accessToken } = getTokens();
  const generation = sessionGeneration;
  const epoch = stored(EPOCH_KEY);
  if (hasPendingLogout()) throw new Error('Logout is pending. Please retry logout first.');
  const url = apiUrl(path);
  const request = { ...init, credentials: 'same-origin' as RequestCredentials };
  let response = await fetch(url, withAuthorization(request, accessToken));


  if (generation !== sessionGeneration || epoch !== stored(EPOCH_KEY)) throw new Error('Session changed');
  if (response.status !== 401 || !accessToken) {
    return response;
  }
  let refreshed: TokenResponse;
  try {
    const current = getTokens().accessToken;
    refreshed = current && current !== accessToken
      ? { access_token: current, token_type: 'bearer' }
      : await (lockHeld ? refreshLocked() : refreshSession());
  } catch (error) {
    if (generation === sessionGeneration && error instanceof RefreshError && error.status === 401) {
      notifyAuthenticationInvalid();
    }
    throw error;
  }
  if (generation !== sessionGeneration || epoch !== stored(EPOCH_KEY)) throw new Error('Session changed');
  requireSameAccount(accessToken, refreshed.access_token);
  response = await fetch(
    url,
    withAuthorization(request, refreshed.access_token),
  );
  if (generation !== sessionGeneration || epoch !== stored(EPOCH_KEY)) throw new Error('Session changed');
  if (response.status === 401 && generation === sessionGeneration) {
    notifyAuthenticationInvalid();
  }
  return response;
}

export function sessionApiJson<T>(path: string, init: RequestInit = {}, onSuccess?: (result: T) => void): Promise<T> {
  return sessionRequest(() => boundedAuthRequest(async (signal) => {
    const headers = new Headers(init.headers);
    if (init.body) headers.set('Content-Type', 'application/json');
    return parseResponse<T>(await authenticatedFetch(path, { ...init, headers, signal }, true));
  }, init.signal), onSuccess);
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

  return parseResponse<T>(response);
}

export async function apiSend<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiFetch(path, init);

  return parseResponse<T>(response);
}

export async function readApiError(response: Response, fallback = `Request failed (${response.status}). Please retry.`): Promise<ApiError> {
  const data: unknown = await response.json().catch(() => null);
  const error = data && typeof data === 'object' ? data as { detail?: unknown; code?: unknown } : null;
  let detail = fallback;
  if (typeof error?.detail === 'string' && error.detail) detail = error.detail;
  else if (Array.isArray(error?.detail) && error.detail.length) {
    detail = error.detail.map((issue: unknown) => {
      if (!issue || typeof issue !== 'object') return 'Invalid value';
      const field = issue as { loc?: unknown; msg?: unknown };
      const location = Array.isArray(field.loc) ? field.loc.slice(1).join('.') : '';
      return `${location || 'Details'}: ${typeof field.msg === 'string' ? field.msg : 'Invalid value'}`;
    }).join('; ');
  }
  // Nightflex sends Retry-After as seconds. Ignore malformed/negative values.
  const header = response.headers.get('Retry-After')?.trim() ?? '';
  const seconds = /^[0-9]+$/.test(header) ? Number(header) : NaN;
  const retryAfter = Number.isFinite(seconds) && seconds > 0 ? Math.min(seconds, 3600) : undefined;
  return new ApiError(response.status, detail, retryAfter, typeof error?.code === 'string' ? error.code : undefined);
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    throw await readApiError(response);
  }

  return response.json();
}
