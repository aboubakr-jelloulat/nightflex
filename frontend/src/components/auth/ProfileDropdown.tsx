import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/auth/useAuth';
import * as profileApi from '../../modules/profile/api';

interface ProfileDropdownProps {
  className?: string;
}

export function ProfileDropdown({ className = '' }: ProfileDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [profile, setProfile] = useState<profileApi.Profile | null>(null);
  const [hasFetchedProfile, setHasFetchedProfile] = useState(false);
  const { logout, isAuthenticated } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    function close() {
      setIsOpen(false);
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        close();
      }
    }
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [isOpen]);

  useEffect(() => {
    setIsOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (isOpen && !hasFetchedProfile && isAuthenticated) {
      setHasFetchedProfile(true);
      profileApi
        .getProfile()
        .then(setProfile)
        .catch(() => setProfile(null));
    }
  }, [isOpen, hasFetchedProfile, isAuthenticated]);

  if (!isAuthenticated) {
    return null;
  }

  const initials = (() => {
    if (!profile) {
      return 'N';
    }
    const first = profile.first_name.trim().charAt(0).toUpperCase();
    const last = profile.last_name.trim().charAt(0).toUpperCase();
    return (first + last).trim() || 'N';
  })();

  async function handleLogout() {
    setIsOpen(false);
    await logout();
    navigate('/login');
  }

  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((current) => !current)}
        className="flex h-10 w-10 items-center justify-center overflow-hidden rounded-full bg-gradient-to-br from-[#E5342A] to-[#C62828] text-white shadow-lg shadow-red-900/20 focus:outline-none focus:ring-2 focus:ring-[#E5342A] focus:ring-offset-2 focus:ring-offset-[#0A0A0B]"
      >
        {profile?.avatar_url ? (
          <img
            src={profile.avatar_url}
            alt="Avatar"
            className="h-full w-full object-cover"
          />
        ) : (
          <span className="text-[15px] font-semibold">{initials}</span>
        )}
      </button>

      {isOpen && (
        <div
          role="menu"
          className="absolute right-0 top-[calc(100%+12px)] w-[288px] rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D]/90 p-5 backdrop-blur-lg"
        >
          <button
            role="menuitem"
            type="button"
            onClick={() => {
              setIsOpen(false);
              navigate('/profile');
            }}
            className="flex h-[48px] w-full items-center gap-3 rounded-xl px-3 text-left transition-colors hover:bg-[#2A2A2E]"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#9A9AA0"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            <span className="text-[16px] font-semibold text-[#F5F5F5]">Profile</span>
          </button>

          <div className="my-1 h-px bg-[#232326]" />

          <button
            role="menuitem"
            type="button"
            onClick={() => {
              void handleLogout();
            }}
            className="flex h-[48px] w-full items-center gap-3 rounded-xl px-3 text-left transition-colors hover:bg-[#2A2A2E]"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#E5342A"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <path d="m16 17 5-5-5-5" />
              <path d="M21 12H9" />
            </svg>
            <span className="text-[16px] font-semibold text-[#E5342A]">Log Out</span>
          </button>
        </div>
      )}
    </div>
  );
}

export default ProfileDropdown;
