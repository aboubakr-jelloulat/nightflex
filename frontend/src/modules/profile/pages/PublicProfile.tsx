import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import * as api from '../api';
import { Avatar } from '../../../components/auth/Avatar';
import { Alert } from '../../../components/auth/Alert';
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

function initials(name: string): string {
  return (name || '?').trim().charAt(0).toUpperCase();
}

export function PublicProfile() {
  const { username } = useParams<{ username: string }>();
  const [profile, setProfile] = useState<api.PublicProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setNotFound(false);
    if (!username) {
      setNotFound(true);
      setLoading(false);
      return;
    }
    api
      .getPublicProfile(username)
      .then((data) => {
        if (!cancelled) setProfile(data);
      })
      .catch(() => {
        if (!cancelled) setNotFound(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [username]);

  if (loading) {
    return <p className="text-[#9A9AA0]">Loading profile…</p>;
  }

  if (notFound || !profile) {
    return <Alert variant="error">User not found</Alert>;
  }

  const avatarSrc = profile.has_avatar && profile.avatar_url ? apiUrl(profile.avatar_url) : null;
  const fullName = `${profile.first_name} ${profile.last_name}`.trim();

  return (
    <section className="space-y-6">
      <header className="flex items-center gap-4">
        <Avatar src={avatarSrc} initials={initials(profile.first_name)} />
        <div>
          <h1 className="text-3xl font-bold text-[#F5F5F5]">{fullName}</h1>
          <p className="mt-1 text-[#9A9AA0]">@{profile.username}</p>
        </div>
      </header>

      <div className="rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D] p-6">
        <dl className="text-sm">
          <FieldRow label="Username" value={profile.username} />
          <FieldRow label="First name" value={profile.first_name} />
          <FieldRow label="Last name" value={profile.last_name} />
          <FieldRow label="Bio" value={profile.bio} />
        </dl>
      </div>
    </section>
  );
}
