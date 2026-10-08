import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../../hooks/auth/useAuth';
import { Button } from '../../../components/auth/Button';
import { Alert } from '../../../components/auth/Alert';
import { SecurityFactorInput } from '../../../components/auth/SecurityFactorInput';
import type { TwoFactorStatus } from '../../auth/api';
import { emptyProof, validProof } from '../../auth/twoFactor';
import * as api from '../api';

export function DeleteProfile({ onOpen, twoFactorStatus }: { onOpen: () => void; twoFactorStatus: TwoFactorStatus | null }) {
  const twoFactorEnabled = twoFactorStatus?.enabled ?? null;
  const { clearSession } = useAuth();
  const dialog = useRef<HTMLDialogElement>(null);
  const busyRef = useRef(false);
  const [status, setStatus] = useState<api.DeletionStatus | null>(null);
  const [password, setPassword] = useState('');
  const [proof, setProof] = useState(emptyProof);
  const [opening, setOpening] = useState(0);
  const [mode, setMode] = useState<'delete' | 'connection'>('delete');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void api.getDeletionStatus().then((value) => { if (active) setStatus(value); }).catch(() => {});
    return () => { active = false; };
  }, []);

  async function open(next: 'delete' | 'connection') {
    onOpen();
    setOpening((current) => current + 1);
    setMode(next); setPassword(''); setProof(emptyProof(twoFactorStatus?.method === 'email' ? 'email_code' : 'totp')); setError(null); setStatus(null);
    dialog.current?.showModal();
    try { setStatus(await api.getDeletionStatus()); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not load account verification.'); }
  }

  async function confirm() {
    if (!status || busyRef.current || !password || twoFactorEnabled === null || (twoFactorEnabled && !validProof(proof))) return;
    busyRef.current = true; setBusy(true); setError(null);
    try {
      const secondFactor = twoFactorEnabled ? { ...proof, code: proof.code.trim() } : undefined;
      if (mode === 'connection') {
        const result = await api.updateGoogleConnection({ password, second_factor: secondFactor });
        setPassword(''); setProof(emptyProof());
        window.location.assign(result.authorization_url);
        return;
      }
      const verified = await api.startDeletion(password, secondFactor);
      setPassword(''); setProof(emptyProof());
      await api.finishDeletion(verified.csrf_token);
      clearSession();
      try { sessionStorage.setItem('nightflex:account-deleted', '1'); } catch { /* Notification is optional. */ }
      window.location.replace('/login');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Deletion failed. Please try again.');
      setProof((current) => ({ ...current, code: '' }));
      try { setStatus(await api.getDeletionStatus()); } catch { /* Keep the original deletion error. */ }
    } finally { busyRef.current = false; setBusy(false); }
  }

  return <>
    {status?.google_connection_required && !status.password_setup_required && <div className="mb-5 space-y-3 text-sm text-[#9A9AA0]">
      <p>Update your Google connection once so Nightflex can disconnect it when you delete your account. Choose the Google account already linked to this profile. This does not delete your account.</p>
      <Button type="button" variant="secondary" onClick={() => { void open('connection'); }}>Update Google connection</Button>
    </div>}
    {status?.password_setup_required && <p className="mb-4 text-sm text-[#9A9AA0]">Sign out and sign in with your connected provider to choose your Nightflex password before deleting your account.</p>}
    <button type="button" onClick={() => { void open('delete'); }} className="text-[15px] text-[#E5342A] hover:text-red-300 transition-colors cursor-pointer">Delete profile</button>
    <dialog ref={dialog} aria-labelledby="delete-profile-title" onCancel={(event) => { if (busy) event.preventDefault(); }}
      onClose={() => { setPassword(''); setProof(emptyProof()); setError(null); }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-none border border-[#343438] bg-[#141416] p-6 text-[#F5F5F5] backdrop:bg-black/70">
      <h2 id="delete-profile-title" className="text-xl font-bold mb-3">{mode === 'connection' ? 'Verify your Google connection update' : 'Permanently delete your account?'}</h2>
      <p className="text-sm text-[#9A9AA0] mb-4">{mode === 'connection' ? 'Verify your account before continuing to Google. This does not delete your account.' : 'Your profile, comments, saved movies, and watch history will be deleted. You will be signed out on all devices. Your Google connection will also be revoked if linked. This cannot be undone.'}</p>
      {error && <Alert variant="error">{error}</Alert>}
      {!status && !error && <p role="status">Loading verification…</p>}
      {status?.cleanup_pending && <p className="my-3 text-sm">Deletion has already started. Confirm to retry the remaining cleanup.</p>}
      {status && <label className="block my-4">Current password
        <input type="password" autoComplete="current-password" value={password} disabled={busy} onChange={(e) => setPassword(e.target.value)} className="block w-full mt-2 rounded-none border border-[#343438] bg-[#1A1A1D] p-3" />
      </label>}
      {status && twoFactorEnabled && <SecurityFactorInput key={opening} method={twoFactorStatus?.method === 'email' ? 'email' : 'totp'} purpose={mode === 'connection' ? 'connection' : 'deletion'} value={proof} onChange={setProof} disabled={busy} />}
      {twoFactorEnabled === null && <p className="my-4 text-sm">Load your profile security settings before continuing.</p>}
      {mode === 'delete' && status?.google_connection_required && <p className="my-4 text-sm">Close this dialog and update your Google connection from your profile first. Then verify your account to confirm deletion.</p>}
      <div className="flex flex-wrap justify-end gap-3 mt-6">
        <Button variant="secondary" disabled={busy} onClick={() => { dialog.current?.close(); }}>Cancel</Button>
        <Button variant={mode === 'connection' ? 'primary' : 'danger'} isLoading={busy}
          disabled={!status || !password || twoFactorEnabled === null || (twoFactorEnabled && !validProof(proof)) || status.password_setup_required || (mode === 'delete' && status.google_connection_required)} onClick={() => { void confirm(); }}>
          {mode === 'connection' ? 'Continue to Google' : 'Delete account'}
        </Button>
      </div>
    </dialog>
  </>;
}
