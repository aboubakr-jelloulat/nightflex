import { useState } from 'react';
import type { EmailChallenge, SecondFactorProof } from '../../modules/auth/api';
import { useExpiry } from '../../hooks/auth/useExpiry';
import { SecondFactorInput } from './SecondFactorInput';
import { Button } from './Button';
import { Alert } from './Alert';

export function EmailCodeInput({ challenge, value, onChange, onResend, disabled = false, receivedAt, showHint = true }: {
  challenge: Omit<EmailChallenge, 'challenge_token'>; value: SecondFactorProof; onChange: (proof: SecondFactorProof) => void;
  onResend: () => Promise<void>; disabled?: boolean; receivedAt?: number; showHint?: boolean;
}) {
  const remaining = useExpiry(challenge.expires_in, receivedAt);
  const lifetime = useExpiry(challenge.challenge_expires_in, receivedAt);
  const cooldown = useExpiry(challenge.resend_after, receivedAt);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function resend() {
    if (sending || disabled || cooldown || !lifetime) return;
    setSending(true); setError(null);
    try { await onResend(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not resend the code.'); }
    finally { setSending(false); }
  }
  return <div className="space-y-3">
    <p className="text-sm text-[#9A9AA0]">Code sent to {challenge.masked_email}.</p>
    {error && <Alert variant="error">{error}</Alert>}
    {!lifetime ? <Alert variant="error">Verification expired. Start again.</Alert> : <>
      {!remaining && value.method === 'email_code' && <Alert variant="error">The code expired. Request a new code.</Alert>}
      <SecondFactorInput value={value} onChange={onChange} disabled={disabled || sending} showHint={showHint} />
      {value.method === 'email_code' && <Button type="button" variant="secondary" disabled={disabled || sending || cooldown > 0}
        isLoading={sending} onClick={() => { void resend(); }}>{cooldown ? `Resend code in ${cooldown}s` : 'Resend code'}</Button>}
    </>}
  </div>;
}
