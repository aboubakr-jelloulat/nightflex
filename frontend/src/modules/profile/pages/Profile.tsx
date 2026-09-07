import { useEffect, useState } from 'react';
import * as api from '../api';
import { Input } from '../../../components/auth/Input';
import { Button } from '../../../components/auth/Button';
import { Alert } from '../../../components/auth/Alert';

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

export function Profile() {
  const [profile, setProfile] = useState<api.Profile | null>(null);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [bio, setBio] = useState('');
  const [avatarUrl, setAvatarUrl] = useState('');
  const [isEditing, setIsEditing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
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
        setFirstName(data.first_name);
        setLastName(data.last_name);
        setBio(data.bio ?? '');
        setAvatarUrl(data.avatar_url ?? '');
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
    };
  }, []);

  const handleUpdateClick = () => {
    if (profile) {
      setFirstName(profile.first_name);
      setLastName(profile.last_name);
      setBio(profile.bio ?? '');
      setAvatarUrl(profile.avatar_url ?? '');
    }
    setError(null);
    setSaved(false);
    setIsEditing(true);
  };

  const handleCancel = () => {
    if (profile) {
      setFirstName(profile.first_name);
      setLastName(profile.last_name);
      setBio(profile.bio ?? '');
      setAvatarUrl(profile.avatar_url ?? '');
    }
    setError(null);
    setSaved(false);
    setIsEditing(false);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSaving(true);
    setSaved(false);
    setError(null);

    try {
      const updated = await api.updateProfile({
        first_name: firstName,
        last_name: lastName,
        bio: bio.trim() ? bio.trim() : null,
        avatar_url: avatarUrl.trim() ? avatarUrl.trim() : null,
      });
      setProfile(updated);
      setSaved(true);
      setIsEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update profile');
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return <p className="text-[#9A9AA0]">Loading profile…</p>;
  }

  if (!profile) {
    return <Alert variant="error">Failed to load profile</Alert>;
  }

  return (
    <section className="space-y-6">
      <header className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-bold text-[#F5F5F5]">Your profile</h1>
          <p className="mt-2 text-[#9A9AA0]">
            {profile.username} · {profile.email}
          </p>
        </div>
        {!isEditing && (
          <button
            type="button"
            onClick={handleUpdateClick}
            className="text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors cursor-pointer"
          >
            Update
          </button>
        )}
      </header>

      {error && <Alert variant="error">{error}</Alert>}
      {saved && <Alert variant="success">Profile updated</Alert>}

      {isEditing ? (
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D] p-6 space-y-5"
        >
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
              className="w-full px-4 py-3 bg-[#0A0A0B] border border-[#2A2A2E] rounded-xl text-[#F5F5F5] placeholder-[#8A8A8E] focus:outline-none focus:ring-2 focus:ring-[#E5342A] focus:border-[#E5342A] transition-colors"
            />
          </div>
          <Input
            label="Avatar URL"
            type="url"
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
          />
          <div className="flex gap-3">
            <Button type="submit" isLoading={isSaving}>
              Save
            </Button>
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
            <FieldRow label="Avatar URL" value={profile.avatar_url} />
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
