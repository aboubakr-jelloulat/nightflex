import type { ReactNode } from 'react';
import { useAuth } from '../../hooks/auth/useAuth';

export function SessionBoundary({ children }: { children: ReactNode }) {
  const { sessionState, sessionError, sessionBusy, retrySession } = useAuth();
  if (sessionState === 'authenticated' || sessionState === 'anonymous') return children;
  const pending = sessionBusy;
  return (
    <main className="min-h-screen flex items-center justify-center bg-[#111113] text-[#F5F5F5] p-6">
      <div className="max-w-md text-center" role={pending ? 'status' : 'alert'}>
        <h1 className="text-xl font-semibold mb-3">{sessionState === 'logout-pending' ? 'Signing out' : 'Your session'}</h1>
        <p>{sessionError || (sessionState === 'logout-pending' ? (pending ? 'Waiting for logout confirmation…' : 'Logout has not been confirmed. Please retry.') : 'Restoring your session…')}</p>
        {!pending && <button type="button" className="mt-5 px-5 py-2 rounded bg-[#E5342A] cursor-pointer"
          onClick={() => { void retrySession(); }}>Retry</button>}
      </div>
    </main>
  );
}
