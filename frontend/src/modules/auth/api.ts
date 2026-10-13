import { oauthProviders, type OAuthProvider } from './providers';
export type { OAuthProvider } from './providers';
import { apiJson, apiUrl, ApiError, readApiError, refreshSession, logoutSession, sessionRequest, sessionApiJson, boundedAuthRequest } from '../../lib/client';

const API_BASE = '/api/v1/auth';

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface MessageResponse {
  detail: string;
}

import type { PolicyAcceptance } from '../legal/policies';

export interface RegisterRequest extends PolicyAcceptance {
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

export interface ForgotPasswordResponse extends MessageResponse { resend_after: number; }

export function forgotPassword(email: string): Promise<ForgotPasswordResponse> {
  return publicAuthRequest<ForgotPasswordResponse>(`${API_BASE}/forgot-password`, {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export function resetPassword(token: string, password: string): Promise<MessageResponse> {
  return publicAuthRequest<MessageResponse>(`${API_BASE}/reset-password`, {
    method: 'POST',
    body: JSON.stringify({ token, password }),
  });
}

export function startRegistration(data: RegisterRequest): Promise<RegistrationSession> {
  return publicAuthRequest<RegistrationSession>(`${API_BASE}/register`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export interface RegistrationSession {
  csrf_token: string;
  masked_email: string;
  expires_in: number;
  challenge_expires_in: number;
  resend_after: number;
  generation: number;
  registration: Pick<RegisterRequest, 'email' | 'username' | 'first_name' | 'last_name'>;
}

export async function getRegistrationSession(): Promise<RegistrationSession | null> {
  try {
    return await publicAuthRequest(`${API_BASE}/register/session`, { method: 'GET' });
  } catch (err) {
    if (err instanceof ApiError && [404, 410].includes(err.status)) return null;
    throw err;
  }
}

function registrationRequest<T>(path: string, csrfToken: string, body?: object): Promise<T> {
  return publicAuthRequest(`${API_BASE}/register/${path}`, {
    method: 'POST', headers: { 'X-Registration-CSRF': csrfToken },
    body: body ? JSON.stringify(body) : undefined,
  });
}

export function verifyRegistration(csrfToken: string, code: string): Promise<TokenResponse> {
  return sessionRequest(() => registrationRequest('verify', csrfToken, { code }));
}

export function resendRegistrationCode(csrfToken: string): Promise<RegistrationSession> {
  return registrationRequest('resend', csrfToken);
}

export function cancelRegistration(csrfToken: string): Promise<void> {
  return registrationRequest('cancel', csrfToken);
}

export function login(data: LoginRequest): Promise<LoginResponse> {
  return sessionRequest(() => publicAuthRequest<LoginResponse>(`${API_BASE}/login`, {
    method: 'POST',
    body: JSON.stringify(data),
  }));
}

export function logout(): Promise<void> {
  return logoutSession();
}

export function refresh(): Promise<TokenResponse> {
  return refreshSession();
}

export interface OAuthEmailChallenge extends Omit<RegistrationSession, 'registration'> {
  mode: 'verify_email';
}
export type OAuthResult = LoginResponse | OAuthEmailChallenge;

export interface OAuthSession {
  csrf_token: string;
  mode: 'sign_in' | 'register' | 'set_password' | 'link_account';
}

// Browser-cookie OAuth requests never enter bearer-token refresh handling.
function oauthRequest<T>(provider: OAuthProvider, path: string, init: RequestInit = {}): Promise<T> {
  return publicAuthRequest<T>(`${API_BASE}/${provider}/${path}`, init);
}

export function getOAuthSession(provider: OAuthProvider): Promise<OAuthSession | OAuthEmailChallenge> {
  return oauthRequest(provider, 'session');
}

export function finishOAuthLogin(provider: OAuthProvider, csrfToken: string, passwords?: { password: string; password_confirm?: string } & Partial<PolicyAcceptance>): Promise<OAuthResult> {
  return sessionRequest(() => oauthRequest<OAuthResult>(provider, 'finish', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken, 'Content-Type': 'application/json' },
    body: passwords ? JSON.stringify(passwords) : undefined,
  }));
}

export function resendOAuthEmail(provider: OAuthProvider, csrfToken: string): Promise<OAuthEmailChallenge> {
  return oauthRequest(provider, 'email/resend', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken },
  });
}

export function verifyOAuthEmail(provider: OAuthProvider, csrfToken: string, code: string): Promise<TokenResponse> {
  return sessionRequest(() => oauthRequest(provider, 'email/verify', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken }, body: JSON.stringify({ code }),
  }));
}

export function cancelOAuthLogin(provider: OAuthProvider, csrfToken: string): Promise<void> {
  return oauthRequest(provider, 'cancel', {
    method: 'POST', headers: { [oauthProviders[provider].csrfHeader]: csrfToken },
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

export type SecurityPurpose = 'deletion' | 'connection' | 'email_change' | 'disable';

export interface SensitiveRequest {
  password: string;
  second_factor?: SecondFactorProof;
}

// Login challenges use browser binding, never bearer refresh/retry handling.
async function publicAuthRequest<T>(path: string, init: RequestInit): Promise<T> {
  return boundedAuthRequest(async (signal) => {
    const headers = new Headers(init.headers);
    if (init.body) headers.set('Content-Type', 'application/json');
    const response = await fetch(apiUrl(path), { ...init, headers, signal, credentials: 'same-origin', cache: 'no-store' });
    if (response.status === 204) return undefined as T;
    if (!response.ok) throw await readApiError(response, `Authentication request failed (${response.status}). Please retry.`);
    const data = await response.json().catch(() => {
      throw new ApiError(response.status, 'Invalid authentication response');
    });
    return data as T;
  }, init.signal);
}

export function verifyTwoFactor(challenge: TwoFactorChallenge, proof: SecondFactorProof): Promise<TokenResponse> {
  return sessionRequest(() => publicAuthRequest<TokenResponse>(`${API_BASE}/2fa/verify`, {
    method: 'POST', headers: { 'X-2FA-CSRF': challenge.csrf_token },
    body: JSON.stringify({ challenge_token: challenge.challenge_token, ...proof }),
  }));
}

export function cancelLoginChallenge(challenge: TwoFactorChallenge): Promise<void> {
  return publicAuthRequest(`${API_BASE}/2fa/cancel`, {
    method: 'POST', headers: { 'X-2FA-CSRF': challenge.csrf_token },
    body: JSON.stringify({ challenge_token: challenge.challenge_token }),
  });
}

export function getTwoFactorStatus(): Promise<TwoFactorStatus> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/2fa/status`, { cache: 'no-store', signal }));
}

export function startEmailEnrollment(request: SensitiveRequest): Promise<EmailChallenge> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/2fa/enable/start`, { method: 'POST', body: JSON.stringify(request), signal }));
}

export function confirmEmailEnrollment(challenge: EmailChallenge, code: string): Promise<TokenResponse> {
  return sessionApiJson(`${API_BASE}/2fa/enable/confirm`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token, code }),
  });
}

export function cancelEmailEnrollment(challenge: EmailChallenge): Promise<void> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/2fa/enable/cancel`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token }), signal,
  }));
}

export function startSecurityChallenge(purpose: SecurityPurpose, targetEmail?: string): Promise<EmailChallenge> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/2fa/security-challenge`, {
    method: 'POST', body: JSON.stringify({ purpose, ...(targetEmail ? { target_email: targetEmail } : {}) }), signal,
  }));
}

export function resendSecurityChallenge(challenge: EmailChallenge): Promise<EmailChallenge> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/2fa/security-challenge/resend`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token }), signal,
  }));
}

export function resendLoginChallenge(challenge: TwoFactorChallenge): Promise<EmailChallenge> {
  return publicAuthRequest(`${API_BASE}/2fa/resend`, {
    method: 'POST', headers: { 'X-2FA-CSRF': challenge.csrf_token },
    body: JSON.stringify({ challenge_token: challenge.challenge_token }),
  });
}

export function disableTwoFactor(request: SensitiveRequest): Promise<TokenResponse> {
  return sessionApiJson(`${API_BASE}/2fa/disable`, {
    method: 'POST', cache: 'no-store', body: JSON.stringify(request),
  });
}
