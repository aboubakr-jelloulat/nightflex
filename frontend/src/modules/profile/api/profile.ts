import { apiJson } from '../../../shell/api/client';

const API_BASE = '/api/v1/profile';

export interface Profile {
  id: string;
  username: string;
  email: string;
  is_verified: boolean;
  first_name: string;
  last_name: string;
  bio: string | null;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProfileUpdateRequest {
  first_name?: string;
  last_name?: string;
  bio?: string | null;
  avatar_url?: string | null;
}

export function getProfile(): Promise<Profile> {
  return apiJson<Profile>(`${API_BASE}/profile`, { method: 'GET' });
}

export function updateProfile(data: ProfileUpdateRequest): Promise<Profile> {
  return apiJson<Profile>(`${API_BASE}/profile`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}
