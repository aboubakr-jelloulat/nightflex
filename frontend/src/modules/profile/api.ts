import { apiFetch, apiJson, apiSend, RefreshError } from '../../lib/client';

const API_BASE = '/api/v1/profile';

export interface Profile {
  id: string;
  username: string;
  email: string;
  is_verified: boolean;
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
  email?: string;
  password?: string;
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

export function getProfile(): Promise<Profile> {
  return apiJson<Profile>(API_BASE, { method: 'GET' });
}

export function getPublicProfile(username: string): Promise<PublicProfile> {
  return apiJson<PublicProfile>(`/api/v1/users/${username}`, { method: 'GET' });
}

export function updateProfile(data: ProfileUpdateRequest): Promise<Profile> {
  return apiJson<Profile>(API_BASE, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export function uploadAvatar(file: File): Promise<Profile> {
  const formData = new FormData();
  formData.append('file', file);
  return apiSend<Profile>(`${API_BASE}/avatar`, { method: 'POST', body: formData });
}

export function deleteAvatar(): Promise<void> {
  return apiSend<void>(`${API_BASE}/avatar`, { method: 'DELETE' });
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
    const response = await apiFetch(`/api/v1/users/by-id/${encodeURIComponent(userId)}`);
    if (!response.ok) throw new PublicProfileError(response.status);
    return response.json();
  } catch (error) {
    if (error instanceof RefreshError) throw new PublicProfileError(error.status);
    throw error;
  }
}
