import { useEffect, useRef, useState, type FormEvent } from 'react';
import { resendSecurityChallenge, type EmailChallenge } from '../../auth/api';
import { emptyProof, validProof } from '../../auth/twoFactor';
import { cancelEmailChange, confirmEmailChange, getProfile } from '../api';
import { ApiError, RefreshError } from '../../../lib/client';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { EmailCodeInput } from '../../../components/auth/EmailCodeInput';
import { Alert } from '../../../components/auth/Alert';
import { Button } from '../../../components/auth/Button';

export function EmailChangeConfirmation({ challenge, email, onConfirmed, onCancel, onSignIn }: {
  challenge: EmailChallenge; email: string; onConfirmed: () => void;
  onCancel: (unconfirmed?: boolean) => void; onSignIn: () => void;
}) {
  const [current, setCurrent] = useState(challenge);
  const [proof, setProof] = useState(() => emptyProof('email_code'));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [terminal, setTerminal] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [cancelFailed, setCancelFailed] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  // Remounting the code input after resend must never restart the operation deadline.
  const lifetime = useExpiry(challenge.challenge_expires_in);
  const submitting = useRef(false);
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  async function run(action: 'confirm' | 'resend' | 'cancel') {
    if (submitting.current || cooldown || (action !== 'cancel' && (terminal || !lifetime))) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      if (action === 'confirm') {
        await confirmEmailChange(current, proof.code.trim());
        if (mounted.current) onConfirmed();
      } else if (action === 'cancel') {
        await cancelEmailChange(current);
        if (mounted.current) onCancel();
      } else {
        const next = await resendSecurityChallenge(current);
        if (mounted.current) { setCurrent(next); setProof(emptyProof('email_code')); }
      }
    } catch (err) {
      if (!mounted.current) return;
      setProof(emptyProof('email_code'));
      if (err instanceof ApiError && err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
      if (action === 'cancel') {
        setCancelFailed(true);
        setError('Cancellation was not confirmed. Retry, or leave verification without cancelling the pending request.');
        if ((err instanceof ApiError || err instanceof RefreshError) && err.status === 401) setUncertain(true);
      } else if (!(err instanceof ApiError) || err.status === 401) {
        // A lost confirmation response may mean the email already changed. Never replay it.
        setTerminal(true); setUncertain(true);
        setError('The result could not be confirmed. Sign in again to check your account before retrying.');
        if (action === 'confirm') {
          try {
            const latest = await getProfile();
            if (mounted.current && latest.email.toLowerCase() === email.trim().toLowerCase()) onConfirmed();
          } catch { /* Reauthentication is the safe recovery when the old session was revoked. */ }
        }
      } else {
        if ([403, 409, 410].includes(err.status) || err.code === 'attempt_exhausted') setTerminal(true);
        setError(err.message);
      }
    } finally {
      submitting.current = false;
      if (mounted.current) setBusy(false);
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (validProof(proof)) void run('confirm');
  }
  return <form onSubmit={submit} className="space-y-4 border border-[#343438] p-4">
    <h2 className="text-xl font-bold">Verify your new email</h2>
    <p className="text-sm text-[#9A9AA0]">Your current email stays active until you confirm the new address.</p>
    {error && <Alert variant="error">{error}</Alert>}
    {cooldown > 0 && <p role="status">Try again in {cooldown}s.</p>}
    {!lifetime && <Alert variant="error">Verification expired. Cancel and start again.</Alert>}
    {!terminal && lifetime > 0 && <EmailCodeInput key={`${current.challenge_token}:${current.generation}`} challenge={current} value={proof}
      onChange={setProof} disabled={busy || cooldown > 0} onResend={() => run('resend')} />}
    <div className="flex flex-wrap gap-3">
      {!terminal && lifetime > 0 && <Button type="submit" isLoading={busy} disabled={busy || cooldown > 0 || !validProof(proof)}>Confirm new email</Button>}
      <Button type="button" variant="secondary" disabled={busy || cooldown > 0} onClick={() => { void run('cancel'); }}>Cancel email change</Button>
      {cancelFailed && <Button type="button" variant="secondary" disabled={busy} onClick={() => onCancel(true)}>Leave verification</Button>}
      {uncertain && <Button type="button" variant="secondary" disabled={busy} onClick={onSignIn}>Sign in again</Button>}
    </div>
  </form>;
}
