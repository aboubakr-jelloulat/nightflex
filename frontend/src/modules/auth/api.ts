import { apiJson } from '../../lib/client';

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
