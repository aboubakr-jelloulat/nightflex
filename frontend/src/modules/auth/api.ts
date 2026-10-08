import { oauthProviders, type OAuthProvider } from './providers';
export type { OAuthProvider } from './providers';
import { apiJson, apiUrl, ApiError } from '../../lib/client';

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

export function login(data: LoginRequest): Promise<LoginResponse> {
  return publicAuthRequest<LoginResponse>(`${API_BASE}/login`, {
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
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 30_000);
  try {
    return await publicAuthRequest<T>(`${API_BASE}/${provider}/${path}`, { ...init, signal: controller.signal });
  } catch (err) {
    if (controller.signal.aborted) {
      throw new Error(`${oauthProviders[provider].label} sign-in took too long. Please start again.`);
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
  }
}

export function getOAuthSession(provider: OAuthProvider): Promise<OAuthSession> {
  return oauthRequest(provider, 'session');
}

export function finishOAuthLogin(provider: OAuthProvider, csrfToken: string, passwords?: { password: string; password_confirm: string }): Promise<LoginResponse> {
  return oauthRequest(provider, 'finish', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken, 'Content-Type': 'application/json' },
    body: passwords ? JSON.stringify(passwords) : undefined,
  });
}

export function oauthStartUrl(provider: OAuthProvider, source: 'login' | 'register'): string {
  return apiUrl(`${API_BASE}/${provider}/start?source=${source}`);
}

export interface SecondFactorProof {
  method: 'totp' | 'email_code';
  challenge_token?: string;
  code: string;
}

export interface TwoFactorChallenge {
  status: 'two_factor_required';
  challenge_token: string;
  expires_in: number;
  methods: string[];
  csrf_token: string;
  masked_email?: string | null;
  resend_after?: number;
  generation?: number;
  challenge_expires_in?: number;
}

export type LoginResponse = TokenResponse | TwoFactorChallenge;

export function isTwoFactorChallenge(value: LoginResponse): value is TwoFactorChallenge {
  return 'status' in value && value.status === 'two_factor_required';
}

export interface TwoFactorStatus {
  enabled: boolean;
  enabled_at: string | null;
  method: 'email' | 'totp' | null;
  masked_email: string;
  enrollment_available: boolean;
}

export interface EmailChallenge {
  challenge_token: string;
  expires_in: number;
  challenge_expires_in: number;
  masked_email: string;
  resend_after: number;
  generation: number;
}

export type SecurityPurpose = 'deletion' | 'connection' | 'email_change';

export interface SensitiveRequest {
  password: string;
  second_factor?: SecondFactorProof;
}

// Login challenges use browser binding, never bearer refresh/retry handling.
async function publicAuthRequest<T>(path: string, init: RequestInit): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await fetch(apiUrl(path), { ...init, headers, credentials: 'same-origin', cache: 'no-store' });
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status,
    typeof data.detail === 'string' ? data.detail : 'Check your verification details and try again.');
  return data as T;
}

export function verifyTwoFactor(challenge: TwoFactorChallenge, proof: SecondFactorProof): Promise<TokenResponse> {
  return publicAuthRequest(`${API_BASE}/2fa/verify`, {
    method: 'POST', headers: { 'X-2FA-CSRF': challenge.csrf_token },
    body: JSON.stringify({ challenge_token: challenge.challenge_token, ...proof }),
  });
}

export function getTwoFactorStatus(): Promise<TwoFactorStatus> {
  return apiJson(`${API_BASE}/2fa/status`, { cache: 'no-store' });
}

export function enableEmailVerification(request?: SensitiveRequest): Promise<TokenResponse> {
  return apiJson(`${API_BASE}/2fa/enable`, { method: 'POST', body: request ? JSON.stringify(request) : undefined });
}

export function startSecurityChallenge(purpose: SecurityPurpose, targetEmail?: string): Promise<EmailChallenge> {
  return apiJson(`${API_BASE}/2fa/security-challenge`, {
    method: 'POST', body: JSON.stringify({ purpose, ...(targetEmail ? { target_email: targetEmail } : {}) }),
  });
}

export function resendSecurityChallenge(challenge: EmailChallenge): Promise<EmailChallenge> {
  return apiJson(`${API_BASE}/2fa/security-challenge/resend`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token }),
  });
}

export function resendLoginChallenge(challenge: TwoFactorChallenge): Promise<EmailChallenge> {
  return publicAuthRequest(`${API_BASE}/2fa/resend`, {
    method: 'POST', headers: { 'X-2FA-CSRF': challenge.csrf_token },
    body: JSON.stringify({ challenge_token: challenge.challenge_token }),
  });
}

export function disableTwoFactor(): Promise<TokenResponse> {
  return apiJson(`${API_BASE}/2fa/disable`, {
    method: 'POST', cache: 'no-store',
  });
}
