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
  status: 'login' | 'registration';
  csrf_token: string;
  first_name: string;
  last_name: string;
}

export interface GoogleRegistration {
  username: string;
  first_name: string;
  last_name: string;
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

export function getGoogleConfiguration(): Promise<{ enabled: boolean }> {
  return googleRequest('config');
}

export function getGoogleSession(): Promise<GoogleSession> {
  return googleRequest('session');
}

export function finishGoogleLogin(csrfToken: string): Promise<TokenResponse> {
  return googleRequest('finish', { method: 'POST', headers: { 'X-Google-CSRF': csrfToken } });
}

export function registerWithGoogle(data: GoogleRegistration, csrfToken: string): Promise<TokenResponse> {
  return googleRequest('register', {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Google-CSRF': csrfToken },
    body: JSON.stringify(data),
  });
}

export function googleStartUrl(source: 'login' | 'register'): string {
  return apiUrl(`${API_BASE}/google/start?source=${source}`);
}
