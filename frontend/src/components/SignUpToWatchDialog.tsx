import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';

interface SignUpToWatchDialogProps {
  open: boolean;
  onClose: () => void;
}

export function SignUpToWatchDialog({ open, onClose }: SignUpToWatchDialogProps) {
  const registerLinkRef = useRef<HTMLAnchorElement>(null);

  useEffect(() => {
    if (!open) return;
    registerLinkRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose, open]);

  if (!open) return null;

  return (
    <div className="torrent-dialog-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="torrent-dialog torrent-dialog--signup"
        role="dialog"
        aria-modal="true"
        aria-labelledby="signup-dialog-title"
        aria-describedby="signup-dialog-description"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <button className="torrent-dialog__close" type="button" aria-label="Close dialog" onClick={onClose}>×</button>
        <div className="signup-dialog__icon" aria-hidden="true">▶</div>
        <span className="torrent-dialog__eyebrow">Watch on Nightflex</span>
        <h2 id="signup-dialog-title">Create an account to watch</h2>
        <p id="signup-dialog-description">Sign up or sign in before starting a movie on Nightflex.</p>
        <Link ref={registerLinkRef} className="signup-dialog__register" to="/register">Create account <span aria-hidden="true">→</span></Link>
        <p className="signup-dialog__signin">Already have an account? <Link to="/login">Sign in</Link></p>
      </section>
    </div>
  );
}
