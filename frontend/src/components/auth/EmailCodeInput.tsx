import { useState } from 'react';
import type { EmailChallenge, SecondFactorProof } from '../../modules/auth/api';
import { useExpiry } from '../../hooks/auth/useExpiry';
import { SecondFactorInput } from './SecondFactorInput';
import { Button } from './Button';
import { Alert } from './Alert';

export function EmailCodeInput({ challenge, value, onChange, onResend, disabled = false, receivedAt, showHint = true }: {
  challenge: Omit<EmailChallenge, 'challenge_token'>; value: SecondFactorProof; onChange: (proof: SecondFactorProof) => void;
  onResend: () => Promise<boolean>; disabled?: boolean; receivedAt?: number; showHint?: boolean;
}) {
  const [generationReceivedAt, setGenerationReceivedAt] = useState(() => Date.now());
  const deadlineStart = receivedAt ?? generationReceivedAt;
  const remaining = useExpiry(challenge.expires_in, deadlineStart);
  const lifetime = useExpiry(challenge.challenge_expires_in, deadlineStart);
  const cooldown = useExpiry(challenge.resend_after, deadlineStart);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  async function resend() {
    if (sending || disabled || cooldown || !lifetime) return;
    setSending(true); setError(null); setMessage(null);
    try {
      if (await onResend()) {
        setGenerationReceivedAt(Date.now());
        setMessage('A new verification code has been sent.');
      }
    }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not resend the code.'); }
    finally { setSending(false); }
  }
  return <div className="space-y-3">
    <p className="wrap-anywhere text-sm text-[#9A9AA0]">Code sent to {challenge.masked_email}.</p>
    {error && <Alert variant="error">{error}</Alert>}
    {message && <Alert variant="success">{message}</Alert>}
    {!lifetime ? <Alert variant="error">Verification expired. Start again.</Alert> : <>
      {!remaining && value.method === 'email_code' && <Alert variant="error">The code expired. Request a new code.</Alert>}
      <SecondFactorInput value={value} onChange={onChange} disabled={disabled || sending} showHint={showHint} />
      {value.method === 'email_code' && <Button type="button" variant="secondary" disabled={disabled || sending || cooldown > 0}
        aria-label={cooldown > 0 ? 'Resend verification code, temporarily unavailable' : 'Resend verification code'}
        isLoading={sending} onClick={() => { void resend(); }}>{cooldown ? `Resend code in ${cooldown}s` : 'Resend code'}</Button>}
    </>}
  </div>;
}
