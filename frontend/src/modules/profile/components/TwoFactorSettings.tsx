import { useRef, useState, type FormEvent } from 'react';
import * as api from '../../auth/api';
import { useAuth } from '../../../hooks/auth/useAuth';
import { ApiError } from '../../../lib/client';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { Button } from '../../../components/auth/Button';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';
import { Switch } from '../../../components/auth/Switch';
import { SecondFactorInput } from '../../../components/auth/SecondFactorInput';
import { EmailCodeInput } from '../../../components/auth/EmailCodeInput';
import { emptyProof, validProof } from '../../auth/twoFactor';

type Action = 'enable' | 'disable';
export function TwoFactorSettings({ status, statusError, onRefresh }: {
  status: api.TwoFactorStatus | null; statusError: string | null; onRefresh: () => Promise<void>;
}) {
  const { acceptSession } = useAuth();
  const [action, setAction] = useState<Action | null>(null);
  const [password, setPassword] = useState('');
  const [proof, setProof] = useState(emptyProof);
  const [challenge, setChallenge] = useState<api.EmailChallenge | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [terminal, setTerminal] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  const submitting = useRef(false);
  function reset() {
    setAction(null); setPassword(''); setProof(emptyProof()); setChallenge(null); setError(null); setTerminal(false);
  }
  function start(next: Action) {
    reset(); setProof(emptyProof(next === 'disable' && status?.method === 'email' ? 'email_code' : 'totp')); setAction(next);
  }
  async function run(work: () => Promise<void>) {
    if (submitting.current || cooldown) return;
    submitting.current = true; setBusy(true); setError(null);
    try { await work(); }
    catch (err) {
      setProof(current => ({ ...current, code: '' }));
      if (err instanceof ApiError) {
        if ([401, 403, 409, 410].includes(err.status) || err.code === 'attempt_exhausted') setTerminal(true);
        if (err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
      }
      setError(err instanceof Error ? err.message : 'Could not update security settings.');
    } finally { submitting.current = false; setBusy(false); }
  }
  async function updated(result: api.TokenResponse) {
    acceptSession(result); reset();
    try { await onRefresh(); }
    catch { setError('The change succeeded. Reload to check your latest security settings.'); }
  }
  function receive(next: api.EmailChallenge) {
    setChallenge(next); setProof({ method: 'email_code', code: '', challenge_token: next.challenge_token });
  }
  const enrollmentConfirm = action === 'enable' && challenge !== null;
  const needsProof = enrollmentConfirm || action === 'disable' || status?.method === 'totp';
  const ready = !terminal && (!needsProof || validProof(proof)) && (enrollmentConfirm || !!password);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!action || !status || !ready) return;
    await run(async () => {
      if (enrollmentConfirm) await updated(await api.confirmEmailEnrollment(challenge!, proof.code.trim()));
      else {
        const request = { password, ...(needsProof ? { second_factor: { ...proof, code: proof.code.trim() } } : {}) };
        if (action === 'disable') await updated(await api.disableTwoFactor(request));
        else { receive(await api.startEmailEnrollment(request)); setPassword(''); }
      }
    });
  }
  function cancel() {
    if (submitting.current) return;
    if (action === 'enable' && challenge) void api.cancelEmailEnrollment(challenge).catch(() => {});
    reset();
  }
  return <section aria-labelledby="two-factor-title" className="border-t border-[#343438] pt-5 space-y-4">
    <div className="flex items-center justify-between gap-4">
      <div><h2 id="two-factor-title" className="text-xl font-bold">Two-step verification</h2>
        <p className="mt-2 text-sm text-[#9A9AA0]">{status?.method === 'totp' ? 'Your authenticator protection is active.' : 'Require a code sent to your email when you sign in.'}</p></div>
      <Switch label="Two-step verification" checked={status?.enabled ?? false}
        disabled={!status || busy || !!action || (!status.enabled && !status.enrollment_available)}
        onChange={() => start(status?.enabled ? 'disable' : 'enable')} />
    </div>
    {status?.method === 'totp' && <Button type="button" variant="secondary" disabled={busy || !!action || !status.enrollment_available}
      onClick={() => start('enable')}>Switch to email verification</Button>}
    {status && !status.enabled && !status.enrollment_available && <Alert variant="error">Email verification is not available yet.</Alert>}
    {statusError && <><Alert variant="error">{statusError}</Alert><Button type="button" variant="secondary" onClick={() => { void onRefresh().catch(() => {}); }}>Retry security settings</Button></>}
    {!status && !statusError && <p role="status">Loading security settings…</p>}
    {error && <Alert variant="error">{error}</Alert>}
    {cooldown > 0 && <p role="status">Try again in {cooldown}s.</p>}
    {action && <form onSubmit={event => { void submit(event); }} className="space-y-4">
      <h3 className="font-semibold">{action === 'disable' ? 'Disable two-step verification' : 'Enable email verification'}</h3>
      <p className="text-sm text-[#9A9AA0]">Confirm your identity to continue. Other sessions will be signed out after the change.</p>
      {terminal ? <Alert variant="error">This verification cannot continue. Cancel and start again.</Alert> : <>
        {!enrollmentConfirm && <Input label="Current password" type="password" autoComplete="current-password" required maxLength={128}
          disabled={busy} value={password} onChange={event => setPassword(event.target.value)} />}
        {challenge ? <EmailCodeInput key={`${challenge.challenge_token}:${challenge.generation}`} challenge={challenge} value={proof}
          onChange={setProof} disabled={busy || cooldown > 0} onResend={() => run(async () => receive(await api.resendSecurityChallenge(challenge)))} />
          : action === 'disable' && status?.method === 'email' ? <Button type="button" variant="secondary" disabled={busy || cooldown > 0}
            onClick={() => { void run(async () => receive(await api.startSecurityChallenge('disable'))); }}>Send verification code</Button>
          : needsProof && <SecondFactorInput value={proof} onChange={setProof} disabled={busy} />}
        <Button type="submit" isLoading={busy} disabled={!ready || busy || cooldown > 0}>{enrollmentConfirm ? 'Confirm and enable' : action === 'disable' ? 'Confirm and disable' : 'Continue'}</Button>
      </>}
      <Button type="button" variant="secondary" disabled={busy} onClick={cancel}>Cancel</Button>
    </form>}
  </section>;
}
