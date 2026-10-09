import { useRef, useState, type FormEvent } from 'react';
import { verifyTwoFactor, resendLoginChallenge, type TokenResponse, type TwoFactorChallenge } from '../../modules/auth/api';
import { EmailCodeInput } from './EmailCodeInput';
import { useExpiry } from '../../hooks/auth/useExpiry';
import { SecondFactorInput } from './SecondFactorInput';
import { emptyProof, validProof } from '../../modules/auth/twoFactor';
import { Alert } from './Alert';
import { Button } from './Button';

export function TwoFactorChallengeForm({ challenge, onVerified, onCancel }: {
  challenge: TwoFactorChallenge; onVerified: (tokens: TokenResponse) => void; onCancel: () => void;
}) {
  const [current, setCurrent] = useState(challenge);
  const email = current.methods.includes('email_code');
  const supported = email || current.methods.includes('totp');
  const [proof, setProof] = useState(() => emptyProof(email ? 'email_code' : 'totp'));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  const remaining = useExpiry(challenge.challenge_expires_in ?? challenge.expires_in);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current || !supported || !remaining || !validProof(proof)) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      const tokens = await verifyTwoFactor(current, { ...proof, code: proof.code.trim() });
      setProof(emptyProof()); onVerified(tokens);
    } catch (err) {
      setProof((current) => ({ ...current, code: '' }));
      setError(err instanceof Error ? err.message : 'Verification failed. Try again.');
    } finally { submitting.current = false; setBusy(false); }
  }

  return <div className="space-y-4">
    <h1 className="text-[28px] font-bold text-[#F5F5F5]">{email ? 'Check your email' : 'Two-factor verification'}</h1>
    <p className="text-sm text-[#9A9AA0]">Complete verification to sign in to Nightflex.</p>
    {error && <Alert variant="error">{error}</Alert>}
    {!supported ? <Alert variant="error">This verification method is no longer available. Start a new sign-in.</Alert>
      : !remaining ? <Alert variant="error">Verification expired. Start a new sign-in.</Alert> : <>
      <p className="text-xs text-[#9A9AA0]">Expires in {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}</p>
      <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
        {email ? <EmailCodeInput key={`${current.challenge_token}:${current.generation ?? 0}`} value={proof} onChange={setProof} disabled={busy}
          challenge={{ challenge_token: current.challenge_token, expires_in: current.expires_in,
            challenge_expires_in: current.challenge_expires_in ?? current.expires_in, masked_email: current.masked_email ?? '',
            resend_after: current.resend_after ?? 0, generation: current.generation ?? 0 }}
          onResend={async () => { const next = await resendLoginChallenge(current); setCurrent({ ...current, ...next }); setProof(emptyProof('email_code')); setError(null); }} />
          : <SecondFactorInput value={proof} onChange={setProof} disabled={busy} />}
        <Button type="submit" isLoading={busy} disabled={!validProof(proof)} className="w-full">Verify and sign in</Button>
      </form>
    </>}
    <Button type="button" variant="secondary" disabled={busy} onClick={onCancel} className="w-full">Start over</Button>
  </div>;
}
