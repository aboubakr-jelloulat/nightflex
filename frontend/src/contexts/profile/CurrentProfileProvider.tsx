import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useAuth } from '../../hooks/auth/useAuth';
import { apiUrl, ApiError, RefreshError } from '../../lib/client';
import { userIdFromAccessToken } from '../../modules/browse/api';
import * as api from '../../modules/profile/api';
import { CurrentProfileContext } from './CurrentProfileContext';

export function CurrentProfileProvider({ children }: { children: ReactNode }) {
  const { accessToken, isRestoring } = useAuth();
  const userId = userIdFromAccessToken(accessToken);
  return (
    <ProfileSession key={userId ?? 'anonymous'} enabled={!!userId && !isRestoring}>
      {children}
    </ProfileSession>
  );
}

function ProfileSession({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const [profile, setProfile] = useState<api.Profile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const active = useRef(false);
  const saving = useRef(false);
  const pendingRead = useRef<Promise<api.Profile> | null>(null);

  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    // Reuse the initial read during Strict Mode's effect replay.
    pendingRead.current ??= api.getProfile();
    void pendingRead.current.then((data) => {
      if (!cancelled) setProfile(data);
    }).catch((err: unknown) => {
      if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load profile');
    });
    return () => { cancelled = true; };
  }, [enabled, attempt]);

  const reloadProfile = useCallback(() => {
    pendingRead.current = null;
    setError(null);
    setAttempt((value) => value + 1);
  }, []);

  // The lock lives above routes so leaving and returning cannot overlap writes.
  async function save(operation: () => Promise<void>): Promise<boolean> {
    if (!active.current || !profile || saving.current) return false;
    saving.current = true;
    setIsSaving(true);
    try {
      await operation();
      return active.current;
    } catch (cause) {
      if (!active.current) return false;
      if ((cause instanceof ApiError && cause.status < 500)
          || (cause instanceof RefreshError && cause.status === 401)) throw cause;
      // A timeout/connection failure does not prove that the server rolled back.
      // Read current state without replaying the write, keeping the save lock held.
      try {
        const latest = await api.getProfile();
        if (!active.current) return false;
        setProfile(latest);
        setRevision(crypto.randomUUID());
      } catch {
        if (!active.current) return false;
        setProfile(null);
        setError('The update could not be confirmed and your profile could not be reloaded. Reload your profile before making another change.');
        throw new Error('The update could not be confirmed. Reload your profile before trying again.');
      }
      throw new Error('The update could not be confirmed and may still complete. Your latest profile has been loaded; review it before trying again.');
    } finally {
      saving.current = false;
      if (active.current) setIsSaving(false);
    }
  }

  function updateProfile(draft: api.ProfileUpdateRequest) {
    return save(async () => {
      const updated = await api.updateProfile(draft);
      if (active.current) setProfile(updated);
    });
  }

  function uploadAvatar(file: File) {
    return save(async () => {
      const updated = await api.uploadAvatar(file);
      if (active.current) {
        setProfile(updated);
        setRevision(crypto.randomUUID());
      }
    });
  }

  function deleteAvatar() {
    return save(async () => {
      await api.deleteAvatar();
      if (active.current) {
        setProfile((current) => current ? { ...current, has_avatar: false, avatar_url: null } : null);
        setRevision(null);
      }
    });
  }

  let avatarSrc: string | null = null;
  if (profile?.has_avatar && profile.avatar_url) {
    const url = new URL(apiUrl(profile.avatar_url));
    if (revision) url.searchParams.set('avatarRevision', revision);
    avatarSrc = url.href;
  }

  return (
    <CurrentProfileContext.Provider value={{
      profile, error, avatarSrc, isSaving,
      isLoading: enabled && !profile && !error,
      reloadProfile, updateProfile, uploadAvatar, deleteAvatar,
    }}>
      {children}
    </CurrentProfileContext.Provider>
  );
}
