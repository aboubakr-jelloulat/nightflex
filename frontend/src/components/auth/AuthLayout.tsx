import type { ReactNode } from 'react';
import './auth.css';

export function AuthLayout({ children, account = false }: { children: ReactNode; account?: boolean }) {
  return (
    <section className="auth-page">
      <div className={`auth-panel${account ? ' auth-panel--account' : ''}`}>
        {children}
      </div>
    </section>
  );
}
