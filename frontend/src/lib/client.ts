import type { TokenResponse } from '../modules/auth/api';

interface Tokens {
  accessToken: string | null;
  refreshToken: string | null;
}

const API_BASE = '/api/v1/auth';

let getTokens: () => Tokens = () => ({ accessToken: null, refreshToken: null });
let notifyTokensRefreshed: (tokens: TokenResponse) => void = () => undefined;

let refreshPromise: Promise<TokenResponse> | null = null;

export function setAuthClientHandlers(handlers: {
  getTokens: () => Tokens;
  onTokensRefreshed: (tokens: TokenResponse) => void;
}) {
  getTokens = handlers.getTokens;
  notifyTokensRefreshed = handlers.onTokensRefreshed;
}

async function callRefreshOnce(refreshToken: string): Promise<TokenResponse> {
  const response = await fetch(`${API_BASE}/refresh`, {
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
    refreshPromise = callRefreshOnce(refreshToken).catch((err) => {
      refreshPromise = null;
      throw err;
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

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const { accessToken, refreshToken } = getTokens();
  let response = await fetch(path, withAuthorization(init, accessToken));

  if (response.status !== 401 || !refreshToken) {
    return response;
  }

  const refreshed = await callRefresh(refreshToken);
  notifyTokensRefreshed(refreshed);
  response = await fetch(
    path,
    withAuthorization(init, refreshed.access_token),
  );
  return response;
}

export async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiFetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init.headers },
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
    throw new Error(detail);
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
    throw new Error(detail);
  }

  return response.json();
}
