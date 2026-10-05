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

export interface GoogleSession {
  csrf_token: string;
  requires_password: boolean;
  is_new_user: boolean;
}

// This browser-cookie flow must not invoke the bearer-token refresh machinery.
async function googleRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(apiUrl(`${API_BASE}/google/${path}`), {
    ...init, credentials: 'same-origin', cache: 'no-store',
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Google sign-in could not be completed. Please try again.');
  }
  return data as T;
}

export function getGoogleSession(): Promise<GoogleSession> {
  return googleRequest('session');
}

export function finishGoogleLogin(csrfToken: string, passwords?: { password: string; password_confirm: string }): Promise<TokenResponse> {
  return googleRequest('finish', { method: 'POST', headers: { 'X-Google-CSRF': csrfToken, 'Content-Type': 'application/json' }, body: passwords ? JSON.stringify(passwords) : undefined });
}

export function googleStartUrl(source: 'login' | 'register'): string {
  return apiUrl(`${API_BASE}/google/start?source=${source}`);
}

export type OAuthProvider = 'google' | '42';
export type OAuthSession = GoogleSession;

async function fortyTwoRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(apiUrl(`${API_BASE}/42/${path}`), {
    ...init, credentials: 'same-origin', cache: 'no-store',
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '42 Intra sign-in could not be completed. Please try again.');
  return data as T;
}

export function getOAuthSession(provider: OAuthProvider): Promise<OAuthSession> {
  return provider === 'google' ? getGoogleSession() : fortyTwoRequest('session');
}

export function finishOAuthLogin(provider: OAuthProvider, csrfToken: string, passwords?: { password: string; password_confirm: string }): Promise<TokenResponse> {
  return provider === 'google' ? finishGoogleLogin(csrfToken, passwords) : fortyTwoRequest('finish', {
    method: 'POST', headers: { 'X-42-CSRF': csrfToken, 'Content-Type': 'application/json' },
    body: passwords ? JSON.stringify(passwords) : undefined,
  });
}

export function fortyTwoStartUrl(source: 'login' | 'register'): string {
  return apiUrl(`${API_BASE}/42/start?source=${source}`);
}
