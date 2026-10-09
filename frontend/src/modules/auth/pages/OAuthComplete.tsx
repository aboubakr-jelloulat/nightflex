import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { Alert } from '../../../components/auth/Alert';
import { Input } from '../../../components/auth/Input';
import { Button } from '../../../components/auth/Button';
import { TwoFactorChallengeForm } from '../../../components/auth/TwoFactorChallengeForm';
import { validatePassword, validatePasswordConfirm } from '../../../lib/validation';
import { oauthProviders } from '../providers';
import { finishOAuthLogin, getOAuthSession, isTwoFactorChallenge, type OAuthProvider, type OAuthSession, type LoginResponse, type TokenResponse, type TwoFactorChallenge } from '../api';

type Completion =
  | { step: 'password'; session: OAuthSession }
  | { step: 'verification'; challenge: TwoFactorChallenge }
  | { step: 'authenticated'; tokens: TokenResponse };
type Step = Exclude<Completion, { step: 'authenticated' }>
  | { step: 'processing' }
  | { step: 'redirecting' }
  | { step: 'failed'; message: string };

function completed(tokens: LoginResponse): Completion {
  return isTwoFactorChallenge(tokens)
    ? { step: 'verification', challenge: tokens }
    : { step: 'authenticated', tokens };
}

export function OAuthComplete({ provider }: { provider: OAuthProvider }) {
  const providerName = oauthProviders[provider].label;
  const { isAuthenticated, acceptOAuthSession } = useAuth();
  const [state, setState] = useState<Step>({ step: 'processing' });
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pending = useRef<Promise<Completion> | null>(null);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (isAuthenticated) return;
    let active = true;
    // Share initialization and automatic completion across Strict Mode replays.
    pending.current ??= getOAuthSession(provider).then(async (session): Promise<Completion> =>
      session.requires_password ? { step: 'password', session }
        : completed(await finishOAuthLogin(provider, session.csrf_token)));
    void pending.current.then((result) => {
      if (!active) return;
      if (result.step === 'authenticated') {
        setState({ step: 'redirecting' });
        acceptOAuthSession(result.tokens);
      } else setState(result);
    }).catch((err: unknown) => {
      if (active) setState({ step: 'failed', message: err instanceof Error ? err.message : `${providerName} sign-in failed. Please start again.` });
    });
    return () => { active = false; };
  }, [isAuthenticated, acceptOAuthSession, provider, providerName]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (state.step !== 'password' || submitting.current) return;
    const validation = [validatePassword(password), validatePasswordConfirm(password, confirm)].find((result) => !result.valid);
    if (validation) { setError(validation.message ?? 'Check your password.'); return; }
    submitting.current = true; setBusy(true); setError(null);
    try {
      const result = completed(await finishOAuthLogin(provider, state.session.csrf_token, { password, password_confirm: confirm }));
      if (!mounted.current) return;
      setPassword(''); setConfirm('');
      if (result.step === 'authenticated') {
        setState({ step: 'redirecting' });
        acceptOAuthSession(result.tokens);
      } else setState(result);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Could not save your password. Please try again.');
    } finally { submitting.current = false; if (mounted.current) setBusy(false); }
  }

  if (isAuthenticated) return <Navigate to="/dashboard" replace />;
  if (state.step === 'processing' || state.step === 'redirecting') return <AuthLayout pending />;
  if (state.step === 'verification') return <AuthLayout><TwoFactorChallengeForm key={state.challenge.challenge_token} challenge={state.challenge}
    onVerified={acceptOAuthSession} onCancel={() => { window.location.replace('/login'); }} /></AuthLayout>;
  if (state.step === 'failed') return <AuthLayout>
    <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">Sign-in could not be completed</h1>
    <Alert variant="error">{state.message}</Alert>
    <p className="mt-6 text-center"><Link to="/login" className="text-[#E5342A]">Back to sign in</Link></p>
  </AuthLayout>;
  const session = state.session;
  return <AuthLayout>
    <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">Choose your Nightflex password</h1>
    {error && <div className="my-4"><Alert variant="error">{error}</Alert></div>}
    <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
      <p className="text-sm text-[#9A9AA0]">Create a password for Nightflex. You can then sign in with {providerName} or your Nightflex username and password.</p>
      <p id="password-requirements" className="text-sm text-[#9A9AA0]">Use 8–128 characters, including uppercase and lowercase letters, a number, and a special character (!@#$%^&amp;*(),.?&quot;:&#123;&#125;|&lt;&gt;).</p>
      <Input label="Nightflex password" type={visible ? 'text' : 'password'} autoComplete="new-password" aria-describedby="password-requirements" required maxLength={128} value={password} disabled={busy} onChange={(e) => setPassword(e.target.value)} />
      <Input label="Confirm Nightflex password" type={visible ? 'text' : 'password'} autoComplete="new-password" required maxLength={128} value={confirm} disabled={busy} onChange={(e) => setConfirm(e.target.value)} />
      <label className="flex gap-2 text-sm text-[#9A9AA0]"><input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />Show passwords</label>
      <Button type="submit" isLoading={busy} disabled={busy}>{session.is_new_user ? 'Create account' : 'Save password and continue'}</Button>
    </form>
    {!busy && <p className="mt-6 text-center"><Link to="/login" className="text-[#E5342A]">Back to sign in</Link></p>}
  </AuthLayout>;
}
