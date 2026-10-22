import { createContext } from 'react';
import type { Profile, ProfileUpdateRequest } from '../../modules/profile/api';

export interface CurrentProfileValue {
  profile: Profile | null;
  isLoading: boolean;
  error: string | null;
  avatarSrc: string | null;
  isSaving: boolean;
  reloadProfile: () => void;
  updateProfile: (draft: ProfileUpdateRequest) => Promise<boolean>;
  uploadAvatar: (file: File) => Promise<boolean>;
  deleteAvatar: () => Promise<boolean>;
}

export const CurrentProfileContext = createContext<CurrentProfileValue | null>(null);
