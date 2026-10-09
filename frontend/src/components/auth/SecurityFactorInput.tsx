import { useState } from 'react';
import * as api from '../../modules/auth/api';
import { SecondFactorInput } from './SecondFactorInput';
import { EmailCodeInput } from './EmailCodeInput';
import { Button } from './Button';
import { Alert } from './Alert';

export function SecurityFactorInput({ method, purpose, value, onChange, targetEmail, disabled = false }: {
  method: 'email' | 'totp'; purpose: api.SecurityPurpose; value: api.SecondFactorProof;
  onChange: (proof: api.SecondFactorProof) => void; targetEmail?: string; disabled?: boolean;
}) {
  const [challenge, setChallenge] = useState<api.EmailChallenge | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (method === 'totp') return <SecondFactorInput value={value} onChange={onChange} disabled={disabled} />;
  async function send() {
    if (sending || disabled) return;
    setSending(true); setError(null);
    try {
      const next = await api.startSecurityChallenge(purpose, targetEmail);
      setChallenge(next); onChange({ method: 'email_code', code: '', challenge_token: next.challenge_token });
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not send the code.'); }
    finally { setSending(false); }
  }
  return <div className="space-y-3">
    {error && <Alert variant="error">{error}</Alert>}
    {challenge ? <><EmailCodeInput key={`${challenge.challenge_token}:${challenge.generation}`}
      challenge={challenge} value={value} onChange={onChange} disabled={disabled || sending}
      onResend={async () => {
        const next = await api.resendSecurityChallenge(challenge); setChallenge(next);
        onChange({ method: 'email_code', code: '', challenge_token: next.challenge_token });
      }} /><button type="button" disabled={disabled || sending} className="block text-sm text-[#E5342A]" onClick={() => { void send(); }}>Start new verification</button></> : <>
      <Button type="button" variant="secondary" isLoading={sending} disabled={disabled} onClick={() => { void send(); }}>Send verification code</Button>
    </>}
  </div>;
}
