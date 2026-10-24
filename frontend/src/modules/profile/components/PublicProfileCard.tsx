import { useState } from 'react';
import type { PublicProfile } from '../api';
import { apiUrl } from '../../../lib/client';

export function PublicProfileCard({ profile }: { profile: PublicProfile }) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const src = profile.has_avatar && profile.avatar_url ? apiUrl(profile.avatar_url) : null;
  const name = `${profile.first_name} ${profile.last_name}`.trim() || profile.username;
  return (
    <>
      <div className="public-profile-card__header">
        <div className="public-profile-card__avatar">
          {src && src !== failedUrl
            ? <img src={src} alt={`${name}'s profile picture`} onError={() => setFailedUrl(src)} />
            : <span aria-label="No profile picture">{name.trim().charAt(0).toUpperCase() || '?'}</span>}
        </div>
        <div className="public-profile-card__identity">
          <h2>{name}</h2>
          <p>@{profile.username}</p>
        </div>
      </div>
      <p className="public-profile-card__bio">{profile.bio?.trim() || 'No bio yet.'}</p>
    </>
  );
}
