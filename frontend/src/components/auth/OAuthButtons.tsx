import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Button } from './Button';
import { Alert } from './Alert';
import { oauthStartUrl } from '../../modules/auth/api';
import { oauthProviders, oauthProviderOrder, type OAuthProvider } from '../../modules/auth/providers';

function errorMessage(provider: OAuthProvider, code: string): string {
  const label = oauthProviders[provider].label;
  const errors: Record<string, string> = {
    credential_missing: `${label} did not provide the connection credential. Please restart sign-in and allow the requested access.`,
    deletion_pending: 'Account deletion is in progress. Sign in with your Nightflex password to retry cleanup from your profile.',
    unavailable: `${label} sign-in is currently unavailable. Please try again later.`,
    cancelled: `${label} sign-in was cancelled. You can try again.`,
    expired: `${label} sign-in expired or was already completed. Please start again.`,
    failed: `${label} sign-in could not be completed. Please try again.`,
    connection_conflict: `This Nightflex account is already connected to a different ${label} account. Use your existing sign-in method.`,
    password_required: 'Use your existing sign-in method or password recovery before connecting this provider.',
    account_mismatch: `Use the same ${label} account you selected to start sign-in.`,
    email_required: `${label} did not provide an email address. An email is required to create your Nightflex account. Please use another sign-in method.`,
    rate_limited: 'Too many sign-in requests. Wait a few minutes before trying again.',
  };
  return errors[code] ?? errors.failed;
}

export function OAuthError() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  const provider = oauthProviderOrder.find((key) => params.has(oauthProviders[key].errorKey));
  if (!provider) return null;
  return <div className="mb-4"><Alert variant="error">{errorMessage(provider, params.get(oauthProviders[provider].errorKey) ?? '')}</Alert></div>;
}

export function OAuthButtons() {
  const { pathname } = useLocation();
  const [starting, setStarting] = useState<OAuthProvider | null>(null);

  useEffect(() => {
    const reset = () => setStarting(null);
    window.addEventListener('pageshow', reset);
    return () => window.removeEventListener('pageshow', reset);
  }, []);

  return <div className="mt-6">
    <div className="mb-6 flex items-center gap-3 text-xs text-[#9A9AA0]">
      <span aria-hidden="true" className="h-px flex-1 bg-[#343438]" />
      <span>or continue with</span>
      <span aria-hidden="true" className="h-px flex-1 bg-[#343438]" />
    </div>
    <div role="group" aria-label="Social sign-in" className="grid grid-cols-1 gap-3">
      {oauthProviderOrder.map((provider) => <Button key={provider} type="button" variant="secondary"
        isLoading={starting === provider} disabled={starting !== null}
        className="w-full flex items-center justify-center gap-3 px-3"
        onClick={() => {
          setStarting(provider);
          window.location.assign(oauthStartUrl(provider, pathname === '/register' ? 'register' : 'login'));
        }}>
        <ProviderLogo provider={provider} />Continue with {oauthProviders[provider].label}
      </Button>)}
    </div>
  </div>;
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
