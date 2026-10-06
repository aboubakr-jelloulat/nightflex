import { oauthProviders, type OAuthProvider } from './providers';
export type { OAuthProvider } from './providers';
import { apiJson, apiUrl } from '../../lib/client';

const API_BASE = '/api/v1/auth';

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface MessageResponse {
  detail: string;
}

export interface RegisterRequest {
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  password: string;
}

interface LoginRequest {
  username: string;
  password: string;
}

export function forgotPassword(email: string): Promise<MessageResponse> {
  return apiJson<MessageResponse>(`${API_BASE}/forgot-password`, {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export function resetPassword(token: string, password: string): Promise<MessageResponse> {
  return apiJson<MessageResponse>(`${API_BASE}/reset-password`, {
    method: 'POST',
    body: JSON.stringify({ token, password }),
  });
}

export function register(data: RegisterRequest): Promise<TokenResponse> {
  return apiJson<TokenResponse>(`${API_BASE}/register`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export function login(data: LoginRequest): Promise<TokenResponse> {
  return apiJson<TokenResponse>(`${API_BASE}/login`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function logout(refreshToken: string): Promise<void> {
  await apiJson<void>(`${API_BASE}/logout`, {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

export function refresh(data: { refresh_token: string }): Promise<TokenResponse> {
  return apiJson<TokenResponse>(`${API_BASE}/refresh`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export interface OAuthSession {
  csrf_token: string;
  requires_password: boolean;
  is_new_user: boolean;
}

// Browser-cookie OAuth requests never enter bearer-token refresh handling.
async function oauthRequest<T>(provider: OAuthProvider, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(apiUrl(`${API_BASE}/${provider}/${path}`), {
    ...init, credentials: 'same-origin', cache: 'no-store',
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : `${oauthProviders[provider].label} sign-in could not be completed. Please try again.`);
  }
  return data as T;
}

export function getOAuthSession(provider: OAuthProvider): Promise<OAuthSession> {
  return oauthRequest(provider, 'session');
}

export function finishOAuthLogin(provider: OAuthProvider, csrfToken: string, passwords?: { password: string; password_confirm: string }): Promise<TokenResponse> {
  return oauthRequest(provider, 'finish', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken, 'Content-Type': 'application/json' },
    body: passwords ? JSON.stringify(passwords) : undefined,
  });
}

export function oauthStartUrl(provider: OAuthProvider, source: 'login' | 'register'): string {
  return apiUrl(`${API_BASE}/${provider}/start?source=${source}`);
}
