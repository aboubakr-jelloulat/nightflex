import { useRef, useState, type FormEvent } from 'react';
import * as api from '../../auth/api';
import { useAuth } from '../../../hooks/auth/useAuth';
import { ApiError } from '../../../lib/client';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { Button } from '../../../components/auth/Button';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';
import { Switch } from '../../../components/auth/Switch';
import { AuthDialog } from '../../../components/auth/AuthDialog';

export function TwoFactorSettings({ status, statusError, onRefresh }: {
  status: api.TwoFactorStatus | null; statusError: string | null; onRefresh: () => Promise<void>;
}) {
  const { acceptSession } = useAuth();
  const [action, setAction] = useState<'disable' | null>(null);
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [terminal, setTerminal] = useState(false);
  const [needsReload, setNeedsReload] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  const submitting = useRef(false);
  function reset() {
    setAction(null); setPassword(''); setError(null); setTerminal(false);
  }
  function startDisable() {
    reset(); setNotice(null); setAction('disable');
  }
  async function enable() {
    if (!status?.enrollment_available) return;
    await run(async () => {
      await updated(await api.enableTwoFactor());
    });
  }
  async function run(work: () => Promise<void>) {
    if (submitting.current || cooldown) return;
    submitting.current = true; setBusy(true); setError(null);
    try { await work(); }
    catch (err) {
      if (err instanceof ApiError) {
        if ([401, 403, 409, 410].includes(err.status) || err.code === 'attempt_exhausted') setTerminal(true);
        if (err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
      }
      if (!(err instanceof ApiError) || err.status >= 500) {
        setTerminal(true);
        setNeedsReload(true);
        try {
          await onRefresh();
          setNeedsReload(false);
          setError('The change was not confirmed. Review your latest security settings before trying again.');
        } catch {
          setError('The change was not confirmed. Reload security settings before trying again.');
        }
      } else setError(err.message);
    } finally { submitting.current = false; setBusy(false); }
  }
  async function updated(result: api.TokenResponse) {
    acceptSession(result);
    const message = action === 'disable' ? 'Two-step verification disabled.' : 'Two-step verification enabled.';
    let reloadFailed = false;
    try { await onRefresh(); }
    catch { reloadFailed = true; }
    reset(); setNotice(message);
    if (reloadFailed) setError('The change succeeded. Reload to check your latest security settings.');
  }
  const ready = !terminal && !!password;
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!action || !status || !ready) return;
    await run(async () => updated(await api.disableTwoFactor({ password })));
  }
  function cancel() {
    if (submitting.current) return;
    reset();
  }
  return <section aria-labelledby="two-factor-title" className="border-t border-[#343438] pt-5 space-y-4">
    <div className="flex items-center justify-between gap-4">
      <div><h2 id="two-factor-title" className="text-xl font-bold">Two-step verification</h2>
        <p className="mt-2 text-sm text-[#9A9AA0]">Require a code sent to your email when you sign in.</p></div>
      <Switch label="Two-step verification" checked={status?.enabled ?? false}
        disabled={!status || terminal || needsReload || busy || cooldown > 0 || (!status.enabled && !status.enrollment_available)}
        onChange={() => { if (status?.enabled) startDisable(); else void enable(); }} />
    </div>
    {status && !status.enabled && !status.enrollment_available && <Alert variant="error">Email verification is not available yet.</Alert>}
    {statusError && <><Alert variant="error">{statusError}</Alert><Button type="button" variant="secondary" onClick={() => { void onRefresh().catch(() => {}); }}>Retry security settings</Button></>}
    {!status && !statusError && <p role="status">Loading security settings…</p>}
    {!action && error && <Alert variant="error">{error}</Alert>}
    {(terminal || needsReload) && <Button type="button" variant="secondary" disabled={busy} onClick={() => {
      if (submitting.current) return;
      submitting.current = true; setBusy(true);
      void onRefresh().then(() => { setNeedsReload(false); reset(); }).catch(() => {
        setError('Could not reload security settings. Please retry.');
      }).finally(() => { submitting.current = false; setBusy(false); });
    }}>Reload security settings</Button>}
    {!action && notice && <Alert variant="success">{notice}</Alert>}
    <AuthDialog open={!!action} title="Disable two-step verification" description="Enter your password to confirm this change."
      busy={busy} onCancel={cancel}>
    {action && <form onSubmit={event => { void submit(event); }} className="space-y-4">
      {error && <Alert variant="error">{error}</Alert>}
      {cooldown > 0 && <p role="status" aria-label="Please wait before trying again.">Try again in {cooldown}s.</p>}
      {terminal ? <Alert variant="error">This verification cannot continue. Cancel and start again.</Alert> : <>
        <Input label="Current password" type="password" autoComplete="current-password" required maxLength={128}
          disabled={busy} value={password} onChange={event => setPassword(event.target.value)} />
      </>}
      <div className="flex flex-wrap gap-4">
        {!terminal && <Button type="submit" isLoading={busy} disabled={!ready || busy || cooldown > 0}>Confirm</Button>}
        <Button type="button" variant="secondary" disabled={busy} onClick={cancel}>Cancel</Button>
      </div>
    </form>}
    </AuthDialog>
  </section>;
}
