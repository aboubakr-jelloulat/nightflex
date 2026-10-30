import { useEffect, useId, useRef, type ReactNode } from 'react';

export function AuthDialog({ open, title, description, busy = false, onCancel, children }: {
  open: boolean; title: string; description?: string; busy?: boolean;
  onCancel: () => void; children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const id = useId();

  useEffect(() => {
    const element = dialog.current;
    if (!open || !element) return;
    const trigger = document.activeElement;
    const overflow = document.body.style.overflow;
    element.showModal();
    document.body.style.overflow = 'hidden';
    return () => {
      element.close();
      document.body.style.overflow = overflow;
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, [open]);

  useEffect(() => {
    if (open) heading.current?.focus();
  }, [open, title, busy]);

  return <dialog ref={dialog} className="auth-panel auth-confirm-dialog" aria-labelledby={`${id}-title`}
    aria-describedby={description ? `${id}-description` : undefined} aria-busy={busy || undefined}
    onCancel={event => { event.preventDefault(); if (!busy) onCancel(); }}
    onKeyDown={event => {
      if (event.key !== 'Tab') return;
      const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('a[href], button, input, select, textarea, [tabindex]'))
        .filter(element => element.tabIndex >= 0 && !element.matches(':disabled') && element.getClientRects().length > 0);
      const first = controls[0], last = controls.at(-1);
      if (!first || !last) { event.preventDefault(); return; }
      if (event.shiftKey && (document.activeElement === first || !controls.includes(document.activeElement as HTMLElement))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus();
      }
    }}>
    {open && <>
      <h2 ref={heading} id={`${id}-title`} tabIndex={-1} className="text-[28px] font-bold text-[#F5F5F5] mb-1">{title}</h2>
      {description && <p id={`${id}-description`} className="text-[14px] text-[#9A9AA0] mb-6">{description}</p>}
      {children}
    </>}
  </dialog>;
}
