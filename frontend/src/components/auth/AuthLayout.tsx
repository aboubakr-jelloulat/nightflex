import type { ReactNode } from 'react';
import './auth.css';

export function AuthLayout({ children, account = false, pending = false }: {
  children?: ReactNode; account?: boolean; pending?: boolean;
}) {
  return (
    <section className="auth-page" aria-busy={pending || undefined}>
      {pending ? <span role="status" className="sr-only">Signing you in…</span> : <div className={`auth-panel${account ? ' auth-panel--account' : ''}`}>
        {children}
      </div>}
    </section>
  );
}
