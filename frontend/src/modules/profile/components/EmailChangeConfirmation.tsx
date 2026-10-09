import { useRef, useState, type FormEvent } from 'react';
import { resendSecurityChallenge, type EmailChallenge } from '../../auth/api';
import { emptyProof, validProof } from '../../auth/twoFactor';
import { confirmEmailChange } from '../api';
import { EmailCodeInput } from '../../../components/auth/EmailCodeInput';
import { Alert } from '../../../components/auth/Alert';
import { Button } from '../../../components/auth/Button';

export function EmailChangeConfirmation({ challenge, onConfirmed, onCancel }: {
  challenge: EmailChallenge; onConfirmed: () => void; onCancel: () => void;
}) {
  const [current, setCurrent] = useState(challenge);
  const [proof, setProof] = useState(() => emptyProof('email_code'));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current || !validProof(proof)) return;
    submitting.current = true; setBusy(true); setError(null);
    try { await confirmEmailChange(current, proof.code.trim()); onConfirmed(); }
    catch (err) { setProof(emptyProof('email_code')); setError(err instanceof Error ? err.message : 'Could not change your email.'); }
    finally { submitting.current = false; setBusy(false); }
  }
  return <form onSubmit={(event) => { void submit(event); }} className="space-y-4 border border-[#343438] p-4">
    <h2 className="text-xl font-bold">Verify your new email</h2>
    <p className="text-sm text-[#9A9AA0]">Your current email stays active until you confirm the new address.</p>
    {error && <Alert variant="error">{error}</Alert>}
    <EmailCodeInput key={`${current.challenge_token}:${current.generation}`} challenge={current} value={proof}
      onChange={setProof} disabled={busy}
      onResend={async () => { setCurrent(await resendSecurityChallenge(current)); setProof(emptyProof('email_code')); }} />
    <div className="flex flex-wrap gap-3">
      <Button type="submit" isLoading={busy} disabled={!validProof(proof)}>Confirm new email</Button>
      <Button type="button" variant="secondary" disabled={busy} onClick={onCancel}>Cancel email change</Button>
    </div>
  </form>;
}
