import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { getPublicProfileById, PublicProfileError, type PublicProfile } from '../api';
import { PublicProfileCard } from './PublicProfileCard';
import './public-profile-card.css';

interface Props {
  userId: string | null;
  children: ReactNode;
  label: string;
  disabled?: boolean;
  onActivate?: () => void;
  menuExpanded?: boolean;
}

export function UserProfileHoverCard(props: Props) {
  return <ProfileHoverTrigger key={props.userId} {...props} />;
}

function ProfileHoverTrigger({ userId, children, label, disabled = false, onActivate, menuExpanded }: Props) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [previousDisabled, setPreviousDisabled] = useState(disabled);
  const [profile, setProfile] = useState<PublicProfile | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [position, setPosition] = useState({ left: 12, top: 12, maxHeight: 'calc(100dvh - 24px)' });
  const trigger = useRef<HTMLButtonElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pointerFocus = useRef(false);
  const cache = useRef<{ profile: PublicProfile; expires: number } | null>(null);
  const pending = useRef<Promise<PublicProfile> | null>(null);
  const visible = open && !disabled && Boolean(userId);

  if (previousDisabled !== disabled) {
    setPreviousDisabled(disabled);
    if (disabled) setOpen(false);
  }

  function clearTimer() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  }
  function close() { clearTimer(); setOpen(false); }
  function show(delay = 0) {
    clearTimer();
    if (disabled || !userId) return;
    timer.current = setTimeout(() => setOpen(true), delay);
  }
  function leave() {
    clearTimer();
    timer.current = setTimeout(() => {
      const hovered = trigger.current?.matches(':hover') || card.current?.matches(':hover');
      if (!hovered && !contains(document.activeElement)) setOpen(false);
    }, 180);
  }
  function contains(target: EventTarget | null) {
    return target instanceof Node && (trigger.current?.contains(target) || card.current?.contains(target));
  }

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  useEffect(() => {
    if (disabled) clearTimer();
  }, [disabled]);

  useEffect(() => {
    if (!visible || !userId) return;
    let active = true;
    if (cache.current && cache.current.expires > Date.now()) {
      setProfile(cache.current.profile);
      setError(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    setProfile(null);
    if (!pending.current) {
      pending.current = getPublicProfileById(userId).then((data) => {
        cache.current = { profile: data, expires: Date.now() + 30_000 };
        return data;
      }).finally(() => { pending.current = null; });
    }
    void pending.current.then((data) => {
      if (active) setProfile(data);
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason : new Error('Couldn’t load profile.'));
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [visible, userId, attempt]);

  useLayoutEffect(() => {
    if (!visible) return;
    function reposition() {
      if (!trigger.current || !card.current) return;
      const anchor = trigger.current.getBoundingClientRect();
      const panel = card.current.getBoundingClientRect();
      const left = Math.max(12, Math.min(anchor.right - panel.width, window.innerWidth - panel.width - 12));
      const below = Math.max(0, window.innerHeight - anchor.bottom - 22);
      const above = Math.max(0, anchor.top - 22);
      const contentHeight = card.current.scrollHeight + 2;
      const useBelow = below >= Math.min(contentHeight, 320) || below >= above;
      const available = Math.min(420, useBelow ? below : above);
      const top = useBelow ? anchor.bottom + 10 : Math.max(12, anchor.top - 10 - Math.min(contentHeight, available));
      setPosition({ left, top, maxHeight: `${available}px` });
    }
    reposition();
    const observer = new ResizeObserver(reposition);
    if (card.current) observer.observe(card.current);
    window.addEventListener('resize', reposition);
    window.addEventListener('scroll', reposition, true);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', reposition);
      window.removeEventListener('scroll', reposition, true);
    };
  }, [visible]);

  useEffect(() => {
    if (!visible) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        if (card.current?.contains(document.activeElement)) trigger.current?.focus();
        close();
      }
    }
    function outside(event: PointerEvent) { if (!contains(event.target)) close(); }
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', outside);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', outside);
    };
  }, [visible]);

  const retryable = !(error instanceof PublicProfileError) || ![401, 404].includes(error.status);
  return (
    <span className="public-profile-trigger">
      <button
        ref={trigger}
        type="button"
        aria-label={label}
        aria-expanded={onActivate ? menuExpanded : visible}
        aria-describedby={visible ? id : undefined}
        className="cursor-pointer rounded-full transition-opacity hover:opacity-80"
        onPointerEnter={(event) => { if (event.pointerType !== 'touch') show(250); }}
        onPointerLeave={leave}
        onPointerDown={() => { pointerFocus.current = true; }}
        onPointerUp={() => { pointerFocus.current = false; }}
        onPointerCancel={() => { pointerFocus.current = false; }}
        onFocus={() => { if (!pointerFocus.current) show(); }}
        onBlur={(event) => { if (!contains(event.relatedTarget)) leave(); }}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' && visible) {
            event.preventDefault();
            clearTimer();
            card.current?.focus();
          }
        }}
        onClick={() => {
          pointerFocus.current = false;
          clearTimer();
          if (onActivate) { setOpen(false); onActivate(); }
          else setOpen((current) => !current);
        }}
      >{children}</button>
      {visible && createPortal(
        <div
          ref={card}
          id={id}
          role="region"
          aria-label="Public profile"
          tabIndex={0}
          className="public-profile-card"
          style={position}
          onPointerEnter={clearTimer}
          onPointerLeave={leave}
          onFocus={clearTimer}
          onBlur={(event) => { if (!contains(event.relatedTarget)) leave(); }}
        >
          <div aria-live="polite" aria-busy={loading}>
            {loading && <p className="public-profile-card__status">Loading profile…</p>}
            {!loading && error && <>
              <p className="public-profile-card__status">{error instanceof PublicProfileError ? error.message : 'Couldn’t load profile.'}</p>
              {retryable && <button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry</button>}
            </>}
            {!loading && !error && profile && <PublicProfileCard profile={profile} />}
          </div>
        </div>, document.body,
      )}
    </span>
  );
}
