import { useEffect, useLayoutEffect, useRef, useState, useCallback, useId } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useAuth } from '../../hooks/auth/useAuth';
import { Avatar } from './Avatar';
import { useCurrentProfile } from '../../hooks/profile/useCurrentProfile';

export function ProfileDropdown() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const { profile, avatarSrc } = useCurrentProfile();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const profileLinkRef = useRef<HTMLAnchorElement>(null);
  const logoutRef = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState({ left: 0, top: 0, maxHeight: 'calc(100dvh - 24px)' });

  const close = useCallback(() => setOpen(false), []);

  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus({ preventScroll: true });
      }
    }
    function onClick(e: PointerEvent) {
      if (!triggerRef.current?.contains(e.target as Node) && !menuRef.current?.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onClick);
    };
  }, [open]);

  useEffect(() => {
    close();
  }, [location, close]);

  useLayoutEffect(() => {
    if (!open) return;
    function reposition() {
      if (!triggerRef.current || !menuRef.current) return;
      const anchor = triggerRef.current.getBoundingClientRect();
      if (anchor.bottom <= 0 || anchor.top >= window.innerHeight) {
        close();
        return;
      }
      const width = menuRef.current.getBoundingClientRect().width;
      const height = menuRef.current.scrollHeight + 2;
      const below = Math.max(0, window.innerHeight - anchor.bottom - 24);
      const above = Math.max(0, anchor.top - 24);
      const useBelow = below >= height || below >= above;
      const available = useBelow ? below : above;
      setPosition({
        left: Math.max(12, Math.min(anchor.right - width, window.innerWidth - width - 12)),
        top: useBelow ? anchor.bottom + 12 : Math.max(12, anchor.top - 12 - Math.min(height, available)),
        maxHeight: `${available}px`,
      });
    }
    reposition();
    profileLinkRef.current?.focus({ preventScroll: true });
    const observer = new ResizeObserver(reposition);
    if (triggerRef.current) observer.observe(triggerRef.current);
    if (menuRef.current) observer.observe(menuRef.current);
    window.addEventListener('resize', reposition);
    window.addEventListener('scroll', reposition, true);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', reposition);
      window.removeEventListener('scroll', reposition, true);
    };
  }, [open, close]);

  const initials = (profile?.first_name || '?').trim().charAt(0).toUpperCase();
  const name = profile ? `${profile.first_name} ${profile.last_name}`.trim() : 'Account';
  const email = profile?.email ?? '';

  const handleLogout = async () => {
    close();
    await logout();
    navigate('/', { replace: true });
  };

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label="Account menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        className="cursor-pointer rounded-full transition-opacity hover:opacity-80"
      >
        <Avatar src={avatarSrc} initials={initials} size={40} />
      </button>

      {open && createPortal(
        <div
          ref={menuRef}
          id={menuId}
          role="region"
          aria-label="Account options"
          style={position}
          className="fixed z-[1100] w-[288px] max-w-[calc(100vw-24px)] overflow-y-auto rounded-2xl border border-[#2A2A2E] bg-[#1A1A1D]/95 backdrop-blur p-[20px] space-y-1 shadow-xl"
          onBlur={(event) => {
            if (event.relatedTarget && !menuRef.current?.contains(event.relatedTarget as Node) && !triggerRef.current?.contains(event.relatedTarget as Node)) close();
          }}
          onKeyDown={(event) => {
            if (event.key !== 'Tab') return;
            const controls = menuRef.current?.querySelectorAll<HTMLElement>('a[href], button:not(:disabled)');
            if (!controls?.length) return;
            const first = controls[0];
            const last = controls[controls.length - 1];
            if (event.shiftKey && document.activeElement === first) {
              event.preventDefault();
              logoutRef.current?.focus();
            } else if (event.key === 'Tab' && !event.shiftKey && event.target === logoutRef.current) {
              event.preventDefault();
              profileLinkRef.current?.focus();
            }
          }}
        >
          <div className="flex items-center gap-3 pb-4 border-b border-[#232326] mb-2">
            <Avatar
              src={avatarSrc}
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
            ref={profileLinkRef}
            to="/profile"
            onClick={close}
            className="flex items-center gap-3 w-full px-2 py-3 rounded-lg text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white transition-colors"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-[#8A8A8E]">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            Profile
          </Link>

          <button
            ref={logoutRef}
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-3 w-full px-2 py-3 rounded-lg text-[15px] text-[#9A9AA0] hover:text-[#E5342A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white transition-colors cursor-pointer"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            Log Out
          </button>
        </div>,
        document.body,
      )}
    </div>
  );
}
