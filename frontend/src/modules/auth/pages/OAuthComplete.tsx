import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { Alert } from '../../../components/auth/Alert';
import { Input } from '../../../components/auth/Input';
import { Button } from '../../../components/auth/Button';
import { validatePassword, validatePasswordConfirm } from '../../../lib/validation';
import { oauthProviders } from '../providers';
import { finishOAuthLogin, getOAuthSession, type OAuthProvider, type OAuthSession, type TokenResponse } from '../api';

type Completion = { session: OAuthSession; tokens?: TokenResponse };

export function OAuthComplete({ provider }: { provider: OAuthProvider }) {
  const providerName = oauthProviders[provider].label;
  const { isAuthenticated, acceptOAuthSession } = useAuth();
  const [session, setSession] = useState<OAuthSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pending = useRef<Promise<Completion> | null>(null);

  useEffect(() => {
    if (isAuthenticated) return;
    let active = true;
    // Share initialization and automatic completion across Strict Mode replays.
    pending.current ??= getOAuthSession(provider).then(async (data) => ({
      session: data,
      tokens: data.requires_password ? undefined : await finishOAuthLogin(provider, data.csrf_token),
    }));
    void pending.current.then((result) => {
      if (!active) return;
      if (result.tokens) acceptOAuthSession(result.tokens);
      else setSession(result.session);
    }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : `${providerName} sign-in failed. Please start again.`);
    });
    return () => { active = false; };
  }, [isAuthenticated, acceptOAuthSession, provider, providerName]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!session || submitting.current) return;
    const validation = [validatePassword(password), validatePasswordConfirm(password, confirm)].find((result) => !result.valid);
    if (validation) { setError(validation.message ?? 'Check your password.'); return; }
    submitting.current = true; setBusy(true); setError(null);
    try {
      const tokens = await finishOAuthLogin(provider, session.csrf_token, { password, password_confirm: confirm });
      setPassword(''); setConfirm('');
      acceptOAuthSession(tokens);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save your password. Please try again.');
    } finally { submitting.current = false; setBusy(false); }
  }

  if (isAuthenticated) return <Navigate to="/dashboard" replace />;
  return <AuthLayout>
    <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">{session ? 'Choose your Nightflex password' : `${providerName} sign-in`}</h1>
    {error && <div className="my-4"><Alert variant="error">{error}</Alert></div>}
    {session ? <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
      <p className="text-sm text-[#9A9AA0]">Create a password for Nightflex. You can then sign in with {providerName} or your Nightflex username and password.</p>
      <p id="password-requirements" className="text-sm text-[#9A9AA0]">Use 8–128 characters, including uppercase and lowercase letters, a number, and a special character (!@#$%^&amp;*(),.?&quot;:&#123;&#125;|&lt;&gt;).</p>
      <Input label="Nightflex password" type={visible ? 'text' : 'password'} autoComplete="new-password" aria-describedby="password-requirements" required maxLength={128} value={password} disabled={busy} onChange={(e) => setPassword(e.target.value)} />
      <Input label="Confirm Nightflex password" type={visible ? 'text' : 'password'} autoComplete="new-password" required maxLength={128} value={confirm} disabled={busy} onChange={(e) => setConfirm(e.target.value)} />
      <label className="flex gap-2 text-sm text-[#9A9AA0]"><input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />Show passwords</label>
      <Button type="submit" isLoading={busy} disabled={busy}>{session.is_new_user ? 'Create account' : 'Save password and continue'}</Button>
    </form> : !error && <p role="status" className="text-[#9A9AA0]">Completing {providerName} sign-in…</p>}
    {!busy && <p className="mt-6 text-center"><Link to="/login" className="text-[#E5342A]">Back to sign in</Link></p>}
  </AuthLayout>;
}
