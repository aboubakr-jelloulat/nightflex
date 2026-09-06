import { useEffect, useState } from 'react';
import * as api from '../api/profile';
import { Input } from '../../../shell/components/Input';
import { Button } from '../../../shell/components/Button';
import { Alert } from '../../../shell/components/Alert';

export function Profile() {
  const [profile, setProfile] = useState<api.Profile | null>(null);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [bio, setBio] = useState('');
  const [avatarUrl, setAvatarUrl] = useState('');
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
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update profile');
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return <p className="text-[#9A9AA0]">Loading profile…</p>;
  }

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold text-[#F5F5F5]">Your profile</h1>
        {profile && (
          <p className="mt-2 text-[#9A9AA0]">
            {profile.username} · {profile.email}
          </p>
        )}
      </header>

      {error && <Alert variant="error">{error}</Alert>}
      {saved && <Alert variant="success">Profile updated</Alert>}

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
        <div>
          <Button type="submit" isLoading={isSaving}>
            Save changes
          </Button>
        </div>
      </form>
    </section>
  );
}
