import { useEffect, useRef } from 'react';

interface NoTorrentDialogProps {
  open: boolean;
  title: string;
  description: string;
  onClose: () => void;
  onBrowse: () => void;
}

export function NoTorrentDialog({ open, title, description, onClose, onBrowse }: NoTorrentDialogProps) {
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    closeButtonRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose, open]);

  if (!open) return null;

  return (
    <div className="torrent-dialog-backdrop" role="presentation" onMouseDown={onClose}>
      <section className="torrent-dialog" role="alertdialog" aria-modal="true" aria-labelledby="torrent-dialog-title" aria-describedby="torrent-dialog-description" onMouseDown={(event) => event.stopPropagation()}>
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
