import { useRef, useState, type FormEvent } from 'react';
import * as api from '../../auth/api';
import { useAuth } from '../../../hooks/auth/useAuth';
import { Button } from '../../../components/auth/Button';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';
import { Switch } from '../../../components/auth/Switch';
import { SecondFactorInput } from '../../../components/auth/SecondFactorInput';
import { emptyProof, validProof } from '../../auth/twoFactor';

type Action = 'migrate';
export function TwoFactorSettings({ status, statusError, onRefresh }: {
  status: api.TwoFactorStatus | null; statusError: string | null; onRefresh: () => Promise<void>;
}) {
  const { acceptSession } = useAuth();
  const [action, setAction] = useState<Action | null>(null);
  const [password, setPassword] = useState('');
  const [proof, setProof] = useState(emptyProof);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  function reset() {
    setAction(null); setPassword(''); setProof(emptyProof()); setError(null);
  }
  function start(next: Action) {
    reset(); setProof(emptyProof(status?.method === 'email' ? 'email_code' : 'totp')); setAction(next);
  }
  async function updated(result: api.TokenResponse) {
    acceptSession(result); reset();
    try { await onRefresh(); }
    catch { setError('The change succeeded. Reload to check your latest security settings.'); }
  }
  async function toggle(enable: boolean) {
    if (submitting.current || !status) return;
    submitting.current = true; setBusy(true); setError(null);
    try { await updated(await (enable ? api.enableEmailVerification() : api.disableTwoFactor())); }
    catch (err) { setError(err instanceof Error ? err.message : `Could not ${enable ? 'enable' : 'disable'} email verification.`); }
    finally { submitting.current = false; setBusy(false); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!action || !status || submitting.current || !password || !validProof(proof)) return;
    submitting.current = true; setBusy(true); setError(null);
    const request = { password, second_factor: { ...proof, code: proof.code.trim() } };
    try {
      await updated(await api.enableEmailVerification(request));
    } catch (err) {
      setProof((current) => ({ ...current, code: '' }));
      setError(err instanceof Error ? err.message : 'Could not update security settings.');
    } finally { submitting.current = false; setBusy(false); }
  }
  const enabled = status?.method === 'email';
  return <section aria-labelledby="two-factor-title" className="border-t border-[#343438] pt-5 space-y-4">
    <div className="flex items-center justify-between gap-4">
      <div><h2 id="two-factor-title" className="text-xl font-bold">Two-step verification</h2>
        <p className="mt-2 text-sm text-[#9A9AA0]">Require a code sent to your email when you sign in.</p></div>
      <Switch label="Two-step verification" checked={enabled}
        disabled={!status || busy || !!action || (!enabled && !status.enrollment_available)}
        onChange={() => { if (!enabled && status?.method === 'totp') start('migrate'); else void toggle(!enabled); }} />
    </div>
    {status?.method === 'totp' && <p className="text-sm text-[#9A9AA0]">Your existing authenticator protection is active. Turn on email verification to switch methods after verifying your account.</p>}
    {status && !enabled && !status.enrollment_available && <Alert variant="error">Email verification is not available yet. Please try again later.</Alert>}
    {statusError && <><Alert variant="error">{statusError}</Alert><Button type="button" variant="secondary" onClick={() => { void onRefresh().catch(() => {}); }}>Retry security settings</Button></>}
    {!status && !statusError && <p role="status" className="text-sm text-[#9A9AA0]">Loading security settings…</p>}
    {error && <Alert variant="error">{error}</Alert>}
    {action && <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
      <h3 className="font-semibold">Switch to email verification</h3>
      <p className="text-sm text-[#9A9AA0]">Verify your account to continue. Other sessions will be signed out after this change.</p>
      <Input label="Current password" type="password" autoComplete="current-password" required maxLength={128} disabled={busy}
        value={password} onChange={(event) => setPassword(event.target.value)} />
      <SecondFactorInput value={proof} onChange={setProof} disabled={busy} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" isLoading={busy} disabled={!password || !validProof(proof)}>Continue</Button>
        <Button type="button" variant="secondary" disabled={busy} onClick={reset}>Cancel</Button>
      </div>
    </form>}
  </section>;
}
