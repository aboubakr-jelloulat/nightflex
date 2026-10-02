import { useEffect, useId, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Button } from './Button';
import { Alert } from './Alert';
import { getGoogleConfiguration, googleStartUrl } from '../../modules/auth/api';

const googleErrors: Record<string, string> = {
  cancelled: 'Google sign-in was cancelled. You can try again.',
  expired: 'Google sign-in expired or was already completed. Please start again.',
  failed: 'Google sign-in could not be completed. Please try again.',
  account_exists: 'An account already uses this email. Sign in using your existing login method. Connecting Google is not available yet.',
  verification_required: 'This account needs additional verification. Use your existing sign-in method.',
};

export function OAuthButtons() {
  const availabilityId = useId();
  const { pathname, search } = useLocation();
  const [enabled, setEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const pending = useRef<ReturnType<typeof getGoogleConfiguration> | null>(null);
  const errorCode = new URLSearchParams(search).get('google_error');
  const error = errorCode ? googleErrors[errorCode] ?? googleErrors.failed : null;

  useEffect(() => {
    let active = true;
    pending.current ??= getGoogleConfiguration();
    void pending.current.then((config) => { if (active) setEnabled(config.enabled); })
      .catch(() => { if (active) setEnabled(false); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  // Back navigation from Google's page must not leave the button stuck loading.
  useEffect(() => {
    const reset = () => setStarting(false);
    window.addEventListener('pageshow', reset);
    return () => window.removeEventListener('pageshow', reset);
  }, []);

  return (
    <div className="mb-6">
      <div role="group" aria-label="Social sign-in" aria-describedby={availabilityId}
        className="grid grid-cols-1 min-[400px]:grid-cols-3 gap-3">
        <Button type="button" variant="secondary" disabled={!enabled || loading} isLoading={starting}
          aria-label="Continue with Google" className="w-full px-3"
          onClick={() => {
            setStarting(true);
            window.location.assign(googleStartUrl(pathname === '/register' ? 'register' : 'login'));
          }}>
          Google
        </Button>
        {['Facebook', '42 intra'].map((provider) => (
          <Button key={provider} type="button" variant="secondary" disabled className="w-full px-3">
            {provider}
          </Button>
        ))}
      </div>
      <p id={availabilityId} className="mt-3 text-center text-sm text-[#9A9AA0]">
        {loading ? 'Checking Google sign-in…' : enabled ? 'Facebook and 42 intra coming soon' : 'Google sign-in is currently unavailable. Facebook and 42 intra coming soon.'}
      </p>
      {error && <div className="mt-4"><Alert variant="error">{error}</Alert></div>}
      <div className="mt-6 flex items-center gap-3 text-xs text-[#9A9AA0]">
        <span aria-hidden="true" className="h-px flex-1 bg-[#2A2A2E]" />
        <span>or continue with username</span>
        <span aria-hidden="true" className="h-px flex-1 bg-[#2A2A2E]" />
      </div>
    </div>
  );
}
