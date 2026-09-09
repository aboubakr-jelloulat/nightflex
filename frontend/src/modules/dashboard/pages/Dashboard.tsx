import { useEffect, useState } from 'react';
import { useAuth } from '../../../hooks/auth/useAuth';
import * as profileApi from '../../../modules/profile/api';

interface JwtPayload {
  sub?: string;
  exp?: number;
}

export function decodeJwtPayload(token: string): JwtPayload | null {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(base64)) as JwtPayload;
  } catch {
    return null;
  }
}

export function Dashboard() {
  const { accessToken, refreshToken, logout } = useAuth();
  const [username, setUsername] = useState<string | null>(null);
  const claims = accessToken ? decodeJwtPayload(accessToken) : null;
  const expiresAt = claims?.exp ? new Date(claims.exp * 1000) : null;

  useEffect(() => {
    let cancelled = false;
    profileApi
      .getProfile()
      .then((profile) => {
        if (!cancelled) setUsername(profile.username);
      })
      .catch(() => {
        if (!cancelled) setUsername(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-3xl font-bold text-[#F5F5F5]">
          {username ? `Welcome ${username}` : 'Welcome to Nightflex'}
        </h1>
        <p className="mt-2 text-[#9A9AA0]">
          You are signed in. Your session is kept alive with a refresh token.
        </p>
      </header>

      <div className="rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D] p-6 space-y-4">
        <h2 className="text-lg font-semibold text-[#F5F5F5]">Session</h2>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-[#9A9AA0]">User ID</dt>
            <dd className="text-[#F5F5F5] font-mono break-all max-w-[70%] text-right">
              {claims?.sub ?? 'unknown'}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#9A9AA0]">Access expires</dt>
            <dd className="text-[#F5F5F5]">
              {expiresAt ? expiresAt.toLocaleTimeString() : 'unknown'}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#9A9AA0]">Refresh token</dt>
            <dd className="text-[#F5F5F5] font-mono break-all max-w-[70%] text-right">
              {refreshToken ? refreshToken.slice(0, 10) + '…' : 'none'}
            </dd>
          </div>
        </dl>
        <button
          onClick={() => void logout()}
          className="inline-flex h-[44px] items-center justify-center rounded-full border border-[#2A2A2E] bg-[#0A0A0B] px-6 text-[15px] font-semibold text-[#F5F5F5] hover:bg-[#2A2A2E]"
        >
          Sign out
        </button>
      </div>
    </section>
  );
}
