import { useEffect, useRef, useState } from 'react';
import * as api from '../../modules/auth/api';
import { ApiError } from '../../lib/client';
import { useExpiry } from '../../hooks/auth/useExpiry';
import { EmailCodeInput } from './EmailCodeInput';
import { Button } from './Button';
import { Alert } from './Alert';

export function SecurityFactorInput({ purpose, value, onChange, targetEmail, disabled = false, onBusyChange }: {
  purpose: api.SecurityPurpose; value: api.SecondFactorProof;
  onChange: (proof: api.SecondFactorProof) => void; targetEmail?: string; disabled?: boolean;
  onBusyChange?: (busy: boolean) => void;
}) {
  const [challenge, setChallenge] = useState<api.EmailChallenge | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [terminal, setTerminal] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  const pending = useRef(false);
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  async function send(resend = false) {
    if (pending.current || disabled || cooldown) return false;
    pending.current = true; setSending(true); setError(null); onBusyChange?.(true);
    if (!resend) onChange({ method: 'email_code', code: '' });
    try {
      const next = resend && challenge ? await api.resendSecurityChallenge(challenge) : await api.startSecurityChallenge(purpose, targetEmail);
      if (!mounted.current) return false;
      setTerminal(false); setChallenge(next); onChange({ method: 'email_code', code: '', challenge_token: next.challenge_token });
      return true;
    } catch (err) {
      if (!mounted.current) return false;
      if (err instanceof ApiError) {
        if ([401, 403, 409, 410].includes(err.status) || err.code === 'attempt_exhausted') {
          setTerminal(true); onChange({ method: 'email_code', code: '' });
        }
        if (err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
      }
      setError(err instanceof Error ? err.message : 'Could not send the code.');
      return false;
    } finally {
      pending.current = false;
      if (mounted.current) { setSending(false); onBusyChange?.(false); }
    }
  }
  return <div className="space-y-3">
    {error && <Alert variant="error">{error}</Alert>}
    {cooldown > 0 && <p>Try again in {cooldown}s.</p>}
    {challenge && !terminal && <EmailCodeInput key={challenge.challenge_token}
      challenge={challenge} value={value} onChange={onChange} disabled={disabled || sending || cooldown > 0}
      onResend={() => send(true)} />}
    <Button type="button" variant="secondary" isLoading={sending} disabled={disabled || sending || cooldown > 0}
      onClick={() => { void send(); }}>{challenge ? 'Start new verification' : 'Send verification code'}</Button>
  </div>;
}
