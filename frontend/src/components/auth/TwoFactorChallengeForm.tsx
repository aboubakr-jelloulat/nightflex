import { useEffect, useRef, useState, type FormEvent } from 'react';
import { verifyTwoFactor, resendLoginChallenge, cancelLoginChallenge, type TokenResponse, type TwoFactorChallenge } from '../../modules/auth/api';
import { ApiError } from '../../lib/client';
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
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const [terminal, setTerminal] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  function failure(err: unknown) {
    if (!mounted.current) return;
    if (err instanceof ApiError) {
      if ([401, 403, 409, 410].includes(err.status) || err.code === 'attempt_exhausted') setTerminal(true);
      if (err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
    }
    setError(err instanceof Error ? err.message : 'Verification failed. Try again.');
  }
  async function resend() {
    if (submitting.current || terminal || cooldown) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      const next = await resendLoginChallenge(current);
      if (mounted.current) { setCurrent({ ...current, ...next }); setProof(emptyProof('email_code')); }
    } catch (err) { failure(err); }
    finally { submitting.current = false; if (mounted.current) setBusy(false); }
  }
  const remaining = useExpiry(challenge.challenge_expires_in ?? challenge.expires_in);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current || !supported || terminal || cooldown || !remaining || !validProof(proof)) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      const tokens = await verifyTwoFactor(current, { ...proof, code: proof.code.trim() });
      if (mounted.current) { setProof(emptyProof()); onVerified(tokens); }
    } catch (err) {
      if (!mounted.current) return;
      setProof((current) => ({ ...current, code: '' }));
      failure(err);
      if (!(err instanceof ApiError)) { setTerminal(true); setError('The sign-in result could not be confirmed. Start a new sign-in.'); }
    } finally { submitting.current = false; if (mounted.current) setBusy(false); }
  }

  function cancel() {
    if (submitting.current) return;
    submitting.current = true;
    // Leaving a stale challenge never depends on cleanup succeeding.
    void cancelLoginChallenge(current).catch(() => {});
    mounted.current = false; setProof(emptyProof()); onCancel();
  }

  return <div className="space-y-4">
    <h1 className="text-[28px] font-bold text-[#F5F5F5]">{email ? 'Check your email' : 'Two-factor verification'}</h1>
    <p className="text-sm text-[#9A9AA0]">Complete verification to sign in to Nightflex.</p>
    {error && <Alert variant="error">{error}</Alert>}
    {cooldown > 0 && <p role="status">Try again in {cooldown}s.</p>}
    {!supported ? <Alert variant="error">This verification method is no longer available. Start a new sign-in.</Alert>
      : terminal || !remaining ? <Alert variant="error">Verification expired. Start a new sign-in.</Alert> : <>
      <p className="text-xs text-[#9A9AA0]">Expires in {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}</p>
      <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
        {email ? <EmailCodeInput key={`${current.challenge_token}:${current.generation ?? 0}`} value={proof} onChange={setProof} disabled={busy || cooldown > 0}
          challenge={{ expires_in: current.expires_in,
            challenge_expires_in: current.challenge_expires_in ?? current.expires_in, masked_email: current.masked_email ?? '',
            resend_after: current.resend_after ?? 0, generation: current.generation ?? 0 }}
          onResend={resend} />
          : <SecondFactorInput value={proof} onChange={setProof} disabled={busy || cooldown > 0} />}
        <Button type="submit" isLoading={busy} disabled={busy || cooldown > 0 || !validProof(proof)} className="w-full">Verify and sign in</Button>
      </form>
    </>}
    <Button type="button" variant="secondary" disabled={busy} onClick={() => { void cancel(); }} className="w-full">Start over</Button>
  </div>;
}
