import { useEffect, useRef, useState, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../../hooks/auth/useAuth';
import { Avatar } from './Avatar';
import * as profileApi from '../../modules/profile/api';
import { apiUrl } from '../../lib/client';

export function ProfileDropdown() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [profile, setProfile] = useState<profileApi.Profile | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    profileApi
      .getProfile()
      .then((data) => {
        if (!cancelled) setProfile(data);
      })
      .catch(() => {
        if (!cancelled) setProfile(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const close = useCallback(() => setOpen(false), []);

  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false);
    }
    function onClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onClick);
    };
  }, [open]);

  useEffect(() => {
    close();
  }, [navigate, close]);

  const initials = (profile?.first_name || '?').trim().charAt(0).toUpperCase();
  const name = profile ? `${profile.first_name} ${profile.last_name}`.trim() : 'Account';
  const email = profile?.email ?? '';
  const avatarUrl = profile?.has_avatar && profile.avatar_url ? apiUrl(profile.avatar_url) : null;

  const handleLogout = async () => {
    close();
    await logout();
    navigate('/login');
  };

  return (
    <div ref={containerRef} className="relative z-[60]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Account menu"
        aria-expanded={open}
        className="cursor-pointer rounded-full ring-1 ring-white/10 transition hover:ring-white/30 focus-visible:outline-2 focus-visible:outline-offset-3 focus-visible:outline-[#E51D2D]"
      >
        <Avatar src={avatarUrl} initials={initials} size={40} />
      </button>

      {open && (
        <div className="absolute right-0 top-full z-[70] mt-3 w-[288px] rounded-xl border border-white/10 bg-[#17181E] p-[16px] shadow-[0_22px_50px_rgba(0,0,0,.45)] space-y-1">
          <div className="flex items-center gap-3 pb-4 border-b border-[#232326] mb-2">
            <Avatar
              src={avatarUrl}
              initials={initials}
              size={44}
            />
            <div className="min-w-0">
              <p className="text-[15px] font-semibold text-[#F5F5F5] truncate">{name}</p>
              {email && (
                <p className="text-[13px] text-[#9A9AA0] truncate">{email}</p>
              )}
            </div>
          </div>

          <Link
            to="/profile"
            onClick={close}
            className="flex items-center gap-3 w-full px-2 py-3 rounded-lg text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-[#8A8A8E]">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            Profile
          </Link>

          <button
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-3 w-full px-2 py-3 rounded-lg text-[15px] font-semibold text-[#F08A92] hover:bg-[#E51D2D]/10 hover:text-[#FFB1B7] focus-visible:outline-2 focus-visible:outline-[#E51D2D] transition-colors cursor-pointer"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            Log Out
          </button>
        </div>
      )}
    </div>
  );
}
