import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Button } from './Button';
import { Alert } from './Alert';
import { googleStartUrl, fortyTwoStartUrl } from '../../modules/auth/api';

const googleErrors: Record<string, string> = {
  credential_missing: 'Google did not provide the connection credential. Please restart sign-in and allow the requested access.',
  deletion_pending: 'Account deletion is in progress. Sign in with your Nightflex password to retry cleanup from your profile.',
  unavailable: 'Google sign-in is currently unavailable. Please try again later.',
  cancelled: 'Google sign-in was cancelled. You can try again.',
  expired: 'Google sign-in expired or was already completed. Please start again.',
  failed: 'Google sign-in could not be completed. Please try again.',
  account_exists: 'An account already uses this email. Sign in using your existing login method. Connecting Google is not available yet.',
  verification_required: 'This account needs additional verification. Use your existing sign-in method.',
};

export function OAuthError() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  const is42 = params.has('intra42_error');
  const errorCode = params.get(is42 ? 'intra42_error' : 'google_error');
  if (!errorCode) return null;
  return <div className="mb-4"><Alert variant="error">{is42 ? (googleErrors[errorCode] ?? googleErrors.failed).replaceAll('Google', '42 Intra') : (googleErrors[errorCode] ?? googleErrors.failed)}</Alert></div>;
}

export function OAuthButtons() {
  const { pathname } = useLocation();
  const [starting, setStarting] = useState<'google' | '42' | null>(null);

  // Back navigation from Google's page must not leave the button stuck loading.
  useEffect(() => {
    const reset = () => setStarting(null);
    window.addEventListener('pageshow', reset);
    return () => window.removeEventListener('pageshow', reset);
  }, []);

  return (
    <div className="mt-6">
      <div className="mb-6 flex items-center gap-3 text-xs text-[#9A9AA0]">
        <span aria-hidden="true" className="h-px flex-1 bg-[#343438]" />
        <span>or continue with</span>
        <span aria-hidden="true" className="h-px flex-1 bg-[#343438]" />
      </div>
      <div role="group" aria-label="Social sign-in" className="grid grid-cols-1 gap-3">
        <Button type="button" variant="secondary" isLoading={starting === 'google'} disabled={starting !== null}
          className="w-full flex items-center justify-center gap-3 px-3"
          onClick={() => {
            setStarting('google');
            window.location.assign(googleStartUrl(pathname === '/register' ? 'register' : 'login'));
          }}>
          <ProviderLogo provider="google" />Continue with Google
        </Button>
        <Button type="button" variant="secondary" className="w-full flex items-center justify-center gap-3 px-3">
          <ProviderLogo provider="facebook" />Continue with Facebook
        </Button>
        <Button type="button" variant="secondary" isLoading={starting === '42'} disabled={starting !== null}
          className="w-full flex items-center justify-center gap-3 px-3"
          onClick={() => {
            setStarting('42');
            window.location.assign(fortyTwoStartUrl(pathname === '/register' ? 'register' : 'login'));
          }}>
          <ProviderLogo provider="42" />Continue with 42 Intra
        </Button>
      </div>
    </div>
  );
}

function ProviderLogo({ provider }: { provider: 'google' | 'facebook' | '42' }) {
  if (provider === 'google') return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" className="shrink-0">
      <path fill="#4285F4" d="M21.6 12.23c0-.71-.06-1.39-.18-2.05H12v3.88h5.38a4.6 4.6 0 0 1-1.99 3.02v2.51h3.23c1.89-1.74 2.98-4.3 2.98-7.36Z" />
      <path fill="#34A853" d="M12 22c2.7 0 4.96-.9 6.62-2.41l-3.23-2.51c-.9.6-2.05.96-3.39.96-2.6 0-4.8-1.76-5.59-4.12H3.07v2.59A10 10 0 0 0 12 22Z" />
      <path fill="#FBBC05" d="M6.41 13.92a6 6 0 0 1 0-3.84V7.49H3.07a10 10 0 0 0 0 9.02l3.34-2.59Z" />
      <path fill="#EA4335" d="M12 5.96c1.47 0 2.79.51 3.82 1.51l2.86-2.87A9.6 9.6 0 0 0 12 2a10 10 0 0 0-8.93 5.49l3.34 2.59C7.2 7.72 9.4 5.96 12 5.96Z" />
    </svg>
  );
  if (provider === 'facebook') return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" className="shrink-0">
      <path fill="#1877F2" d="M24 12a12 12 0 1 0-13.875 11.855V15.47H7.078V12h3.047V9.356c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953h-1.513c-1.49 0-1.956.925-1.956 1.875V12h3.328l-.532 3.469h-2.796v8.386A12 12 0 0 0 24 12Z" />
    </svg>
  );
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="currentColor" className="shrink-0">
      <path d="M0 16.42h8.84v4.42h4.42v-7.99H4.42l8.84-8.85H8.84L0 12.84Zm15.16-8 4.42-4.42H15.16Zm4.42 0L15.16 12.84v4.42h4.42v-4.42L24 8.42V4h-4.42Zm0 8.84V21.68L24 17.26Z" />
    </svg>
  );
}
