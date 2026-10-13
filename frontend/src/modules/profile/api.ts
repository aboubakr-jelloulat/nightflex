import { apiFetch, apiJson, apiSend, ApiError, RefreshError, boundedAuthRequest, sessionApiJson } from '../../lib/client';
import type { SecondFactorProof, SensitiveRequest, EmailChallenge } from '../auth/api';

const API_BASE = '/api/v1/profile';

export const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
const ALLOWED_AVATAR_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);

export function validateAvatar(file: File): string | null {
  if (file.size > MAX_AVATAR_BYTES) return 'Avatar image must be 2 MB or smaller.';
  if (!ALLOWED_AVATAR_TYPES.has(file.type)) return 'Choose a JPEG, PNG, or WebP image.';
  return null;
}

export interface Profile {
  id: string;
  username: string;
  email: string;
  is_verified: boolean;
  email_change_unavailable_reason: string | null;
  first_name: string;
  last_name: string;
  bio: string | null;
  has_avatar: boolean;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProfileUpdateRequest {
  username?: string;
  first_name?: string;
  last_name?: string;
  bio?: string | null;
}

export interface PublicProfile {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  bio: string | null;
  has_avatar: boolean;
  avatar_url: string | null;
}

export function getProfile(signal?: AbortSignal): Promise<Profile> {
  return boundedAuthRequest(requestSignal => apiJson<Profile>(API_BASE, { method: 'GET', signal: requestSignal }), signal);
}

export function updateProfile(data: ProfileUpdateRequest): Promise<Profile> {
  return boundedAuthRequest(signal => apiJson<Profile>(API_BASE, {
    method: 'PUT',
    body: JSON.stringify(data),
    signal,
  }));
}

export async function uploadAvatar(file: File): Promise<Profile> {
  const error = validateAvatar(file);
  if (error) throw new Error(error);
  const formData = new FormData();
  formData.append('file', file);
  try {
    return await boundedAuthRequest(signal => apiSend<Profile>(`${API_BASE}/avatar`, { method: 'POST', body: formData, signal }));
  } catch (error) {
    if (error instanceof ApiError && error.status === 413) {
      throw new ApiError(413, 'The upload is too large for the server. Please choose a smaller image.');
    }
    throw error;
  }
}

export function deleteAvatar(): Promise<void> {
  return boundedAuthRequest(signal => apiSend<void>(`${API_BASE}/avatar`, { method: 'DELETE', signal }));
}

export class PublicProfileError extends Error {
  status: number;
  constructor(status: number) {
    super(status === 404 ? 'Profile unavailable.' : status === 401 ? 'Sign in to view this profile.' : 'Couldn’t load profile.');
    this.status = status;
  }
}

export async function getPublicProfileById(userId: string): Promise<PublicProfile> {
  try {
    return await boundedAuthRequest(async signal => {
      const response = await apiFetch(`/api/v1/users/by-id/${encodeURIComponent(userId)}`, { signal });
      if (!response.ok) throw new PublicProfileError(response.status);
      return response.json();
    });
  } catch (error) {
    if (error instanceof RefreshError) throw new PublicProfileError(error.status);
    throw error;
  }
}


export interface DeletionStatus {
  password_setup_required: boolean;
  google_connection_required: boolean;
  can_finish: boolean;
  can_cancel: boolean;
  phase: 'ready' | 'revoking' | 'revoked' | 'deleting' | 'blocked' | null;
  expires_in: number;
  csrf_token: string | null;
  cleanup_pending: boolean;
}

export function getDeletionStatus(): Promise<DeletionStatus> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/deletion`, { method: 'GET', cache: 'no-store', signal }));
}

export function startDeletion(password: string, secondFactor?: SecondFactorProof): Promise<{ csrf_token: string }> {
  return sessionApiJson(`${API_BASE}/deletion/start`, { method: 'POST', body: JSON.stringify({ password, second_factor: secondFactor }) });
}

export function finishDeletion(csrf: string, onConfirmed?: () => void): Promise<void> {
  return sessionApiJson(`${API_BASE}/deletion/finish`, { method: 'POST', headers: { 'X-Deletion-CSRF': csrf } }, onConfirmed);
}

export function cancelDeletion(csrf: string): Promise<void> {
  return sessionApiJson(`${API_BASE}/deletion/cancel`, { method: 'POST', headers: { 'X-Deletion-CSRF': csrf } });
}


export function updateGoogleConnection(verification: SensitiveRequest): Promise<{ authorization_url: string }> {
  return sessionApiJson('/api/v1/auth/google/connection/start', { method: 'POST', body: JSON.stringify(verification) });
}

export function startEmailChange(email: string, request: SensitiveRequest): Promise<EmailChallenge> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/email-change/start`, { method: 'POST', body: JSON.stringify({ email, ...request }), signal }));
}

export function confirmEmailChange(challenge: EmailChallenge, code: string): Promise<Profile> {
  return sessionApiJson(`${API_BASE}/email-change/confirm`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token, code }),
  });
}

export function cancelEmailChange(challenge: EmailChallenge): Promise<void> {
  return boundedAuthRequest(signal => apiJson(`${API_BASE}/email-change/cancel`, {
    method: 'POST', body: JSON.stringify({ challenge_token: challenge.challenge_token }), signal,
  }));
}
