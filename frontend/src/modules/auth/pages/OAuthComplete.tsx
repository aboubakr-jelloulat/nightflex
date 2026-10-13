import { useEffect, useRef, useState, type FormEvent } from 'react';
import { PolicyAgreement } from '../../legal/PolicyAgreement';
import { policyAcceptance } from '../../legal/policies';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { Alert } from '../../../components/auth/Alert';
import { Input } from '../../../components/auth/Input';
import { Button } from '../../../components/auth/Button';
import { RegistrationVerification } from '../../../components/auth/RegistrationVerification';
import { ApiError } from '../../../lib/client';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { TwoFactorChallengeForm } from '../../../components/auth/TwoFactorChallengeForm';
import { validatePassword, validatePasswordConfirm } from '../../../lib/validation';
import { oauthProviders } from '../providers';
import { cancelOAuthLogin, finishOAuthLogin, getOAuthSession, resendOAuthEmail, verifyOAuthEmail, isTwoFactorChallenge, type OAuthProvider, type OAuthSession, type OAuthResult, type OAuthEmailChallenge, type TokenResponse, type TwoFactorChallenge } from '../api';

type Completion =
  | { step: 'password'; session: OAuthSession }
  | { step: 'email'; session: OAuthEmailChallenge }
  | { step: 'verification'; challenge: TwoFactorChallenge }
  | { step: 'authenticated'; tokens: TokenResponse };
type Step = Exclude<Completion, { step: 'authenticated' }>
  | { step: 'processing' }
  | { step: 'redirecting' }
  | { step: 'failed'; message: string };

function completed(tokens: OAuthResult): Completion {
  if ('mode' in tokens) return { step: 'email', session: tokens };
  return isTwoFactorChallenge(tokens)
    ? { step: 'verification', challenge: tokens }
    : { step: 'authenticated', tokens };
}

export function OAuthComplete({ provider }: { provider: OAuthProvider }) {
  const providerName = oauthProviders[provider].label;
  const { isAuthenticated, acceptSession } = useAuth();
  const [state, setState] = useState<Step>({ step: 'processing' });
  const [policiesAccepted, setPoliciesAccepted] = useState(false);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState({ seconds: 0, at: Date.now() });
  const remaining = useExpiry(cooldown.seconds, cooldown.at);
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
      session.mode === 'verify_email' ? { step: 'email', session } : session.mode !== 'sign_in' ? { step: 'password', session }
        : completed(await finishOAuthLogin(provider, session.csrf_token)));
    void pending.current.then((result) => {
      if (!active) return;
      if (result.step === 'authenticated') {
        setState({ step: 'redirecting' });
        acceptSession(result.tokens);
      } else setState(result);
    }).catch((err: unknown) => {
      if (active) setState({ step: 'failed', message: err instanceof Error ? err.message : `${providerName} sign-in failed. Please start again.` });
    });
    return () => { active = false; };
  }, [isAuthenticated, acceptSession, provider, providerName]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (state.step !== 'password' || submitting.current || remaining > 0) return;
    if (state.session.mode === 'register' && !policiesAccepted) {
      setPolicyError('Please agree to the Terms of Service and acknowledge the Privacy Policy.'); return;
    }
    const linking = state.session.mode === 'link_account';
    const validation = linking
      ? (!password ? { valid: false, message: 'Enter your existing Nightflex password.' } : undefined)
      : [validatePassword(password), validatePasswordConfirm(password, confirm)].find((result) => !result.valid);
    if (validation) { setError(validation.message ?? 'Check your password.'); return; }
    submitting.current = true; setBusy(true); setError(null);
    try {
      const result = completed(await finishOAuthLogin(provider, state.session.csrf_token, linking ? { password } : { password, password_confirm: confirm, ...(state.session.mode === 'register' ? policyAcceptance : {}) }));
      if (!mounted.current) return;
      setPassword(''); setConfirm('');
      if (result.step === 'authenticated') {
        setState({ step: 'redirecting' });
        acceptSession(result.tokens);
      } else setState(result);
    } catch (err) {
      if (!mounted.current) return;
      if (err instanceof ApiError && err.retryAfter) setCooldown({ seconds: err.retryAfter, at: Date.now() });
      if (err instanceof ApiError && ['attempt_expired', 'restart_required', 'attempt_exhausted', 'request_rejected'].includes(err.code ?? '')) {
        setPassword(''); setConfirm(''); setState({ step: 'failed', message: err.message });
      } else {
        // A send/response failure may have committed a pending draft. Restore only; never replay finish.
        try {
          if (err instanceof ApiError && err.status < 500) throw err;
          const restored = await getOAuthSession(provider);
          if (mounted.current && restored.mode === 'verify_email') {
            setPassword(''); setConfirm(''); setState({ step: 'email', session: restored });
          }
        } catch { /* Keep the original error; the user can restart safely. */ }
        if (mounted.current) setError(err instanceof Error ? err.message : 'Could not complete sign-in. Please try again.');
      }
    } finally { submitting.current = false; if (mounted.current) setBusy(false); }
  }

  async function cancel(destination: string) {
    if (state.step !== 'password' || submitting.current) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      await cancelOAuthLogin(provider, state.session.csrf_token);
      setPassword(''); setConfirm('');
      window.location.replace(destination);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Could not cancel sign-in. Try again.');
    } finally { submitting.current = false; if (mounted.current) setBusy(false); }
  }

  if (isAuthenticated) return <Navigate to="/dashboard" replace />;
  if (state.step === 'processing' || state.step === 'redirecting') return <AuthLayout pending />;
  if (state.step === 'email') return <AuthLayout>
    {error && <Alert variant="error">{error}</Alert>}
    <RegistrationVerification key={state.session.csrf_token} session={state.session} restartLabel="Cancel and restart sign-in"
      onVerified={acceptSession} onBack={() => { window.location.replace('/login'); }}
      operations={{
        load: async () => { const current = await getOAuthSession(provider); return current.mode === 'verify_email' ? current : null; },
        verify: (csrf, code) => verifyOAuthEmail(provider, csrf, code),
        resend: async (csrf) => { const next = await resendOAuthEmail(provider, csrf); setError(null); return next; },
        cancel: (csrf) => cancelOAuthLogin(provider, csrf),
      }} />
  </AuthLayout>;
  if (state.step === 'verification') return <AuthLayout><TwoFactorChallengeForm key={state.challenge.challenge_token} challenge={state.challenge}
    onVerified={acceptSession} onCancel={() => { window.location.replace('/login'); }} /></AuthLayout>;
  if (state.step === 'failed') return <AuthLayout>
    <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">Sign-in could not be completed</h1>
    <Alert variant="error">{state.message}</Alert>
    <p className="mt-6 text-center"><Link to="/login" className="text-[#E5342A]">Back to sign in</Link></p>
  </AuthLayout>;
  const session = state.session;
  const linking = session.mode === 'link_account';
  return <AuthLayout>
    <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">{linking ? `Connect ${providerName}` : 'Choose your Nightflex password'}</h1>
    {error && <div className="my-4"><Alert variant="error">{error}</Alert></div>}
    {remaining > 0 && <p role="status">Try again in {remaining}s.</p>}
    <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
      <p className="text-sm text-[#9A9AA0]">{linking
        ? `An account already uses this email. Enter your Nightflex password to connect ${providerName}.`
        : `Create a password for Nightflex. You can then sign in with ${providerName} or your Nightflex username and password.`}</p>
      {!linking && <p id="password-requirements" className="text-sm text-[#9A9AA0]">Use 8–128 characters. Spaces and passphrases are welcome; avoid common passwords.</p>}
      <Input label="Nightflex password" type={visible ? 'text' : 'password'} autoComplete={linking ? "current-password" : "new-password"} aria-describedby={linking ? undefined : "password-requirements"} required maxLength={128} value={password} disabled={busy} onChange={(e) => setPassword(e.target.value)} />
      {!linking && <Input label="Confirm Nightflex password" type={visible ? 'text' : 'password'} autoComplete="new-password" required maxLength={128} value={confirm} disabled={busy} onChange={(e) => setConfirm(e.target.value)} />}
      <label className="flex gap-2 text-sm text-[#9A9AA0]"><input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />{linking ? 'Show password' : 'Show passwords'}</label>
      {session.mode === 'register' && <PolicyAgreement checked={policiesAccepted} error={policyError} disabled={busy}
        onChange={(value) => { setPoliciesAccepted(value); setPolicyError(null); }} />}
      <Button type="submit" isLoading={busy} disabled={busy || remaining > 0}>{linking ? 'Connect and sign in' : session.mode === 'register' ? 'Create account' : 'Save password and continue'}</Button>
    </form>
    <div className="mt-6 flex justify-center gap-4">
      {linking && <button type="button" disabled={busy} onClick={() => { void cancel('/forgot-password'); }} className="text-[#E5342A]">Forgot password?</button>}
      <button type="button" disabled={busy} onClick={() => { void cancel('/login'); }} className="text-[#E5342A]">Back to sign in</button>
    </div>
  </AuthLayout>;
}
