import { useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';
import { Avatar } from '../../../components/auth/Avatar';
import { validateUsername } from '../../../lib/validation';
import { apiUrl } from '../../../lib/client';

function FieldRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex justify-between gap-4 py-3 border-b border-[#232326] last:border-0">
      <dt className="text-[14px] text-[#9A9AA0]">{label}</dt>
      <dd className="text-[15px] text-[#F5F5F5] text-right max-w-[60%] break-words">
        {value || '—'}
      </dd>
    </div>
  );
}

function initials(firstName: string): string {
  return (firstName || '?').trim().charAt(0).toUpperCase();
}

export function Profile() {
  const [profile, setProfile] = useState<api.Profile | null>(null);
  const [username, setUsername] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [bio, setBio] = useState('');
  const [email, setEmail] = useState('');
  const [emailPassword, setEmailPassword] = useState('');
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [hasAvatar, setHasAvatar] = useState(false);
  const [pendingPreview, setPendingPreview] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const data = await api.getProfile();
        if (cancelled) return;
        setProfile(data);
        setUsername(data.username);
        setFirstName(data.first_name);
        setLastName(data.last_name);
        setBio(data.bio ?? '');
        setEmail(data.email);
        setAvatarUrl(data.avatar_url ? apiUrl(data.avatar_url) : null);
        setHasAvatar(data.has_avatar);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load profile');
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
      if (pendingPreview) URL.revokeObjectURL(pendingPreview);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUpdateClick = () => {
    if (profile) {
      setUsername(profile.username);
      setFirstName(profile.first_name);
      setLastName(profile.last_name);
      setBio(profile.bio ?? '');
      setEmail(profile.email);
      setEmailPassword('');
    }
    setError(null);
    setSaved(false);
    setIsEditing(true);
  };

  const handleCancel = () => {
    if (profile) {
      setUsername(profile.username);
      setFirstName(profile.first_name);
      setLastName(profile.last_name);
      setBio(profile.bio ?? '');
      setEmail(profile.email);
      setEmailPassword('');
    }
    if (pendingPreview) URL.revokeObjectURL(pendingPreview);
    setPendingPreview(null);
    setError(null);
    setSaved(false);
    setIsEditing(false);
  };

  const emailChanged = isEditing && email.trim() !== (profile?.email ?? '');

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!email.trim()) return;
    const usernameResult = validateUsername(username.trim());
    if (!usernameResult.valid) {
      setError(usernameResult.message);
      return;
    }
    if (emailChanged && !emailPassword) {
      setError('Enter your current password to change email');
      return;
    }
    setSaved(false);
    setError(null);

    try {
      const draft: api.ProfileUpdateRequest = {
        username: username.trim(),
        first_name: firstName,
        last_name: lastName,
        bio: bio.trim() ? bio.trim() : null,
      };
      if (emailChanged) {
        draft.email = email.trim();
        draft.password = emailPassword;
      }
      const updated = await api.updateProfile(draft);
      setProfile(updated);
      setEmailPassword('');
      setSaved(true);
      setIsEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update profile');
    }
  };

  const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    if (pendingPreview) URL.revokeObjectURL(pendingPreview);
    setPendingPreview(URL.createObjectURL(file));
    try {
      const updated = await api.uploadAvatar(file);
      setProfile(updated);
      setAvatarUrl(updated.avatar_url ? apiUrl(updated.avatar_url) : null);
      setHasAvatar(updated.has_avatar);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to upload avatar');
    } finally {
      if (pendingPreview) {
        URL.revokeObjectURL(pendingPreview);
        setPendingPreview(null);
      }
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleRemoveAvatar = async () => {
    setError(null);
    try {
      await api.deleteAvatar();
      setHasAvatar(false);
      setAvatarUrl(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove avatar');
    }
  };

  if (isLoading) {
    return <p className="text-[#9A9AA0]">Loading profile…</p>;
  }

  if (!profile) {
    return <Alert variant="error">Failed to load profile</Alert>;
  }

  const displayAvatarSrc = pendingPreview || (hasAvatar ? avatarUrl : null);

  return (
    <section className="space-y-6">
      <header className="flex items-start justify-between">
        {!isEditing && (
          <div className="flex w-full items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <Avatar src={displayAvatarSrc} initials={initials(firstName)} />
              <div>
                <h1 className="text-3xl font-bold text-[#F5F5F5]">
                  {firstName} {lastName}
                </h1>
                <p className="mt-1 text-[#9A9AA0]">@{profile.username}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleUpdateClick}
              className="text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors cursor-pointer"
            >
              Update
            </button>
          </div>
        )}
      </header>

      {error && <Alert variant="error">{error}</Alert>}
      {saved && <Alert variant="success">Profile updated</Alert>}

      {isEditing ? (
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D] p-6 space-y-5"
        >
          <div className="flex items-center gap-4">
            <Avatar src={displayAvatarSrc} initials={initials(firstName)} />
            <div className="flex flex-col gap-2">
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="text-[14px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors cursor-pointer self-center"
                >
                  Change photo
                </button>
                {hasAvatar && (
                  <button
                    type="button"
                    onClick={handleRemoveAvatar}
                    className="text-[14px] text-[#9A9AA0] hover:text-[#E5342A] transition-colors cursor-pointer self-center"
                  >
                    Remove
                  </button>
                )}
              </div>
              <span className="text-[12px] text-[#8A8A8E]">
                JPEG, PNG or WebP · up to 2MB
              </span>
            </div>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={handleFileSelect}
          />
          <Input
            label="Username"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
          <Input
            label="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          {emailChanged && (
            <Input
              label="Current password"
              type="password"
              value={emailPassword}
              onChange={(e) => setEmailPassword(e.target.value)}
              required
            />
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="First name"
              value={firstName}
              onChange={(e) => setFirstName(e.target.value)}
              required
            />
            <Input
              label="Last name"
              value={lastName}
              onChange={(e) => setLastName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-[6px]">
            <label className="block text-sm font-medium text-[#9A9AA0]">Bio</label>
            <textarea
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              maxLength={2000}
              rows={4}
              placeholder="A few words about you"
              className="w-full px-4 py-3 bg-[#1A1A1D] border border-[#2A2A2E] rounded-xl text-[#F5F5F5] placeholder-[#8A8A8E] focus:outline-none focus:ring-2 focus:ring-[#E5342A] focus:border-[#E5342A] transition-colors"
            />
          </div>
          <div className="flex gap-3">
            <button
              type="submit"
              className="text-[14px] text-[#9A9AA0] hover:text-[#E5342A] transition-colors cursor-pointer self-center"
            >
              Save
            </button>
            <button
              type="button"
              onClick={handleCancel}
              className="text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors cursor-pointer"
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D] p-6">
          <dl className="text-sm">
            <FieldRow label="Username" value={profile.username} />
            <FieldRow label="Email" value={profile.email} />
            <FieldRow label="First name" value={profile.first_name} />
            <FieldRow label="Last name" value={profile.last_name} />
            <FieldRow label="Bio" value={profile.bio} />
            <FieldRow
              label="Member since"
              value={new Date(profile.created_at).toLocaleDateString()}
            />
          </dl>
        </div>
      )}
    </section>
  );
}
