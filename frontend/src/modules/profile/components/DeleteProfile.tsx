import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { ApiError, RefreshError } from '../../../lib/client';
import { Button } from '../../../components/auth/Button';
import { Alert } from '../../../components/auth/Alert';
import { SecurityFactorInput } from '../../../components/auth/SecurityFactorInput';
import type { TwoFactorStatus } from '../../auth/api';
import { emptyProof, validProof } from '../../auth/twoFactor';
import * as api from '../api';

export function DeleteProfile({ onOpen, twoFactorStatus }: { onOpen: () => void; twoFactorStatus: TwoFactorStatus | null }) {
  const { clearSession } = useAuth();
  const navigate = useNavigate();
  const dialog = useRef<HTMLDialogElement>(null);
  const mounted = useRef(false);
  const generation = useRef(0);
  const busyRef = useRef(false);
  const factorPending = useRef(false);
  const [factorBusy, setFactorBusy] = useState(false);
  const [status, setStatus] = useState<api.DeletionStatus | null>(null);
  const [receivedAt, setReceivedAt] = useState(Date.now());
  const [password, setPassword] = useState('');
  const [proof, setProof] = useState(emptyProof);
  const [opening, setOpening] = useState(0);
  const [mode, setMode] = useState<'delete' | 'connection'>('delete');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reauthenticate, setReauthenticate] = useState(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const cooldown = useExpiry(retry.seconds, retry.at);
  const lifetime = useExpiry(status?.expires_in ?? 0, receivedAt);
  const resumable = mode === 'delete' && status?.can_finish && lifetime > 0 && !!status.csrf_token;
  const protectedAccount = twoFactorStatus?.enabled ?? null;
  const blocked = busy || loading || factorBusy;
  const current = (id: number) => mounted.current && generation.current === id;

  function receive(value: api.DeletionStatus) { setStatus(value); setReceivedAt(Date.now()); }
  function clearProof() {
    setPassword(''); setProof(emptyProof(twoFactorStatus?.method === 'email' ? 'email_code' : 'totp'));
  }
  function outcomeNotice(pending: boolean) {
    try {
      if (pending) sessionStorage.setItem('nightflex:deletion-unconfirmed', '1');
      else sessionStorage.removeItem('nightflex:deletion-unconfirmed');
    } catch { /* Notifications are optional. */ }
  }
  useEffect(() => {
    mounted.current = true;
    const id = generation.current;
    void api.getDeletionStatus().then(value => { if (current(id)) receive(value); }).catch(() => {});
    return () => { mounted.current = false; generation.current++; };
  }, []);

  async function load(id: number) {
    setLoading(true);
    try {
      const value = await api.getDeletionStatus();
      if (current(id)) { receive(value); setReauthenticate(false); }
      return value;
    } finally { if (current(id)) setLoading(false); }
  }
  function showError(err: unknown) {
    if (err instanceof ApiError && err.retryAfter) setRetry({ seconds: err.retryAfter, at: Date.now() });
    if ((err instanceof ApiError || err instanceof RefreshError) && err.status === 401) setReauthenticate(true);
    setError(err instanceof Error ? err.message : 'Could not complete the request.');
  }
  async function open(next: 'delete' | 'connection') {
    if (busyRef.current || factorPending.current) return;
    const id = ++generation.current;
    onOpen(); setOpening(id); setMode(next); clearProof(); setError(null); setNotice(null);
    setStatus(null); setReauthenticate(false); dialog.current?.showModal();
    try { await load(id); }
    catch (err) { if (current(id)) showError(err); }
  }
  function closed() {
    generation.current++; clearProof(); setError(null); setLoading(false);
    factorPending.current = false; setFactorBusy(false); setOpening(value => value + 1);
  }
  function close() {
    if (busyRef.current || factorPending.current) return;
    closed(); dialog.current?.close();
  }
  async function checkStatus() {
    if (busyRef.current || factorPending.current || loading || cooldown) return;
    const id = ++generation.current;
    setError(null);
    try { await load(id); if (current(id)) outcomeNotice(false); }
    catch (err) { if (current(id)) showError(err); }
  }
  async function confirm() {
    if (!status || busyRef.current || factorPending.current || loading || cooldown || reauthenticate) return;
    if (!resumable && (!password || protectedAccount === null || (protectedAccount && !validProof(proof)))) return;
    if (status.password_setup_required || (mode === 'delete' && status.google_connection_required)) return;
    const id = generation.current;
    busyRef.current = true; setBusy(true); setError(null); setNotice(null);
    let finishing = false;
    try {
      const secondFactor = protectedAccount ? { ...proof, code: proof.code.trim() } : undefined;
      if (mode === 'connection') {
        const result = await api.updateGoogleConnection({ password, second_factor: secondFactor });
        if (current(id)) { clearProof(); window.location.assign(result.authorization_url); }
        return;
      }
      let csrf = resumable ? status.csrf_token! : null;
      if (!csrf) {
        const verified = await api.startDeletion(password, secondFactor);
        if (!current(id)) return;
        csrf = verified.csrf_token;
        receive({ ...status, can_finish: true, csrf_token: csrf, expires_in: 600, cleanup_pending: true,
          phase: status.cleanup_pending ? status.phase : 'ready', can_cancel: !status.cleanup_pending || status.phase === 'ready' });
      }
      clearProof(); finishing = true;
      await api.finishDeletion(csrf, () => {
        // Accepted under the session lock, before a queued login can change cookies.
        if (current(id)) {
          outcomeNotice(false);
          try { sessionStorage.setItem('nightflex:account-deleted', '1'); } catch { /* Optional notice. */ }
        }
        clearSession();
        if (current(id)) window.location.replace('/login');
      });
    } catch (err) {
      if (!current(id)) return;
      clearProof(); showError(err);
      if (mode === 'delete') {
        const uncertain = !(err instanceof ApiError) || err.status >= 500;
        if (finishing && uncertain) {
          setError('Deletion was not confirmed. Check its status before retrying; a timeout does not cancel server cleanup.');
          outcomeNotice(true);
        }
        // Reconcile state, never automatically replay a destructive request.
        try { await load(id); if (current(id)) outcomeNotice(false); }
        catch (statusError) {
          if (current(id)) {
            setStatus(null);
            if ((statusError instanceof ApiError || statusError instanceof RefreshError) && statusError.status === 401) setReauthenticate(true);
          }
        }
      }
    } finally {
      busyRef.current = false;
      if (current(id)) { clearProof(); setBusy(false); }
    }
  }
  async function cancelPending() {
    if (busyRef.current || factorPending.current || loading || cooldown || !status?.can_cancel || !status.csrf_token) return;
    const id = generation.current;
    busyRef.current = true; setBusy(true); setError(null); clearProof();
    try {
      await api.cancelDeletion(status.csrf_token);
      if (!current(id)) return;
      receive({ ...status, phase: null, cleanup_pending: false, can_finish: false, can_cancel: false, csrf_token: null, expires_in: 0 });
      setNotice('The pending deletion was cancelled. Your account remains active.'); outcomeNotice(false);
    } catch (err) {
      if (current(id)) {
        showError(err);
        setNotice('Cancellation was not confirmed. Closing this dialog does not cancel a pending deletion.');
        try { await load(id); } catch { if (current(id)) setStatus(null); }
      }
    } finally { busyRef.current = false; if (current(id)) setBusy(false); }
  }
  const ready = !!status && !blocked && !cooldown && !reauthenticate && !status.password_setup_required
    && !(mode === 'delete' && status.google_connection_required)
    && (resumable || (!!password && protectedAccount !== null && (!protectedAccount || validProof(proof))));
  return <>
    {status?.google_connection_required && !status.password_setup_required && <div className="mb-5 space-y-3 text-sm text-[#9A9AA0]">
      <p>Update your Google connection so Nightflex can disconnect it during deletion. This does not delete your account.</p>
      <Button type="button" variant="secondary" disabled={blocked} onClick={() => { void open('connection'); }}>Update Google connection</Button>
    </div>}
    {status?.password_setup_required && <p className="mb-4 text-sm text-[#9A9AA0]">Sign in with your connected provider to choose a Nightflex password before deleting your account.</p>}
    <button type="button" disabled={blocked} onClick={() => { void open('delete'); }} className="text-[15px] text-[#E5342A] hover:text-red-300">Delete profile</button>
    <dialog ref={dialog} aria-labelledby="delete-profile-title" onCancel={event => { event.preventDefault(); close(); }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-none border border-[#343438] bg-[#141416] p-6 text-[#F5F5F5] backdrop:bg-black/70">
      <h2 id="delete-profile-title" className="text-xl font-bold mb-3">{mode === 'connection' ? 'Verify your Google connection update' : 'Permanently delete your account?'}</h2>
      <p className="text-sm text-[#9A9AA0] mb-4">{mode === 'connection' ? 'Verify your account before continuing to Google. This does not delete your account.' : 'Your profile, comments, saved movies, and watch history will be deleted. Once cleanup starts, this action cannot be undone.'}</p>
      {error && <Alert variant="error">{error}</Alert>}
      {notice && <p role="status" className="my-3 text-sm">{notice}</p>}
      {loading && <p role="status">Checking deletion status…</p>}
      {cooldown > 0 && <p role="status">Try again in {cooldown}s.</p>}
      {status?.cleanup_pending && <p className="my-3 text-sm">{status.phase === 'ready' ? 'Deletion is verified but cleanup has not started.' : 'Cleanup has started and cannot be cancelled. Retry to finish it.'}</p>}
      {status?.cleanup_pending && !resumable && !loading && <p className="my-3 text-sm">Verify your password and enabled factor again to continue cleanup.</p>}
      {status && !resumable && !reauthenticate && <>
        <label className="block my-4">Current password
          <input type="password" autoComplete="current-password" maxLength={128} value={password} disabled={blocked} onChange={event => setPassword(event.target.value)} className="block w-full mt-2 rounded-none border border-[#343438] bg-[#1A1A1D] p-3" />
        </label>
        {protectedAccount && <SecurityFactorInput key={opening} method={twoFactorStatus?.method === 'email' ? 'email' : 'totp'} purpose={mode === 'connection' ? 'connection' : 'deletion'} value={proof} onChange={setProof} disabled={busy || loading || cooldown > 0}
          onBusyChange={value => { factorPending.current = value; setFactorBusy(value); }} />}
        {protectedAccount === null && <p className="my-4 text-sm">Load your profile security settings before continuing.</p>}
      </>}
      {mode === 'delete' && status?.google_connection_required && <p className="my-4 text-sm">Close this dialog and update your Google connection from your profile first.</p>}
      <div className="flex flex-wrap justify-end gap-3 mt-6">
        <Button type="button" variant="secondary" disabled={busy || factorBusy} onClick={close}>Close</Button>
        <Button type="button" variant="secondary" disabled={blocked || cooldown > 0} onClick={() => { void checkStatus(); }}>Check status</Button>
        {mode === 'delete' && status?.can_cancel && lifetime > 0 && <Button type="button" variant="secondary" disabled={blocked || cooldown > 0} onClick={() => { void cancelPending(); }}>Cancel pending deletion</Button>}
        {reauthenticate ? <Button type="button" disabled={blocked} onClick={() => { clearSession(); navigate('/login', { replace: true, state: { message: 'Sign in with your password to check deletion status and retry cleanup.' } }); }}>Sign in again</Button>
          : <Button type="button" variant={mode === 'connection' ? 'primary' : 'danger'} isLoading={busy} disabled={!ready} onClick={() => { void confirm(); }}>{mode === 'connection' ? 'Continue to Google' : resumable ? 'Retry remaining cleanup' : 'Delete account'}</Button>}
      </div>
    </dialog>
  </>;
}
