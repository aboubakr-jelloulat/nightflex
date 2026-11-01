import { useEffect, useRef } from 'react';

interface NoTorrentDialogProps {
  open: boolean;
  title: string;
  description: string;
  onClose: () => void;
  onBrowse: () => void;
  returnFocusTo?: HTMLElement | null;
}

export function NoTorrentDialog({ open, title, description, onClose, onBrowse, returnFocusTo }: NoTorrentDialogProps) {
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open) return;
    const previousFocus = returnFocusTo ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    closeButtonRef.current?.focus();
    const trapFocus = (event: KeyboardEvent) => {
      if (event.key !== 'Tab') return;
      const buttons = dialogRef.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)');
      if (!buttons?.length) return;
      const first = buttons[0];
      const last = buttons[buttons.length - 1];
      if (!dialogRef.current?.contains(document.activeElement) ||
          (event.shiftKey && document.activeElement === first) ||
          (!event.shiftKey && document.activeElement === last)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener('keydown', trapFocus);
    return () => {
      document.removeEventListener('keydown', trapFocus);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, [open, returnFocusTo]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose, open]);

  if (!open) return null;

  return (
    <div className="torrent-dialog-backdrop" role="presentation" onMouseDown={onClose}>
      <section ref={dialogRef} className="torrent-dialog" role="alertdialog" aria-modal="true" aria-labelledby="torrent-dialog-title" aria-describedby="torrent-dialog-description" onMouseDown={(event) => event.stopPropagation()}>
        <button ref={closeButtonRef} className="torrent-dialog__close" type="button" aria-label="Close dialog" onClick={onClose}>×</button>
        <span className="torrent-dialog__eyebrow">Availability</span>
        <h2 id="torrent-dialog-title">{title}</h2>
        <p id="torrent-dialog-description">{description}</p>
        <div className="torrent-dialog__actions">
          <button type="button" onClick={onBrowse}>Browse other movies</button>
          <button type="button" onClick={onClose}>Not now</button>
        </div>
      </section>
    </div>
  );
}
