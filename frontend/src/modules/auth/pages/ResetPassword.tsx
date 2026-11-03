import { AuthLayout } from '../../../components/auth/AuthLayout';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { resetPassword, validateResetToken } from '../api';
import { ApiError, reconcileRecoverySession } from '../../../lib/client';
import { useAuth } from '../../../hooks/auth/useAuth';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import { validatePassword, validatePasswordConfirm } from '../../../lib/validation';

export function ResetPassword() {
  const location = useLocation();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  // Query support preserves already-delivered links during deployment; new mail uses fragments.
  const [token, setToken] = useState(() => new URLSearchParams(location.hash.slice(1)).get('token')
    ?? new URLSearchParams(location.search).get('token') ?? '');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(location.state?.passwordResetComplete === true);
  const [invalid, setInvalid] = useState(false);
  const [linkStatus, setLinkStatus] = useState<'checking' | 'valid' | 'error'>('checking');
  const [linkAttempt, setLinkAttempt] = useState(0);
  const [checking, setChecking] = useState(false);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState({ seconds: 0, at: Date.now() });
  const remaining = useExpiry(cooldown.seconds, cooldown.at);
  const busy = useRef(false);
  const checkingRef = useRef(false);

  useEffect(() => {
    if (!token || done || invalid) return;
    const controller = new AbortController();
    let active = true;
    validateResetToken(token, controller.signal).then(() => {
      if (active) setLinkStatus('valid');
    }).catch((err: unknown) => {
      if (!active) return;
      if (err instanceof ApiError && [400, 410, 422].includes(err.status)) {
        setInvalid(true);
        setToken('');
      } else {
        setLinkStatus('error');
      }
    });
    return () => { active = false; controller.abort(); };
  }, [token, done, invalid, linkAttempt]);

  useEffect(() => {
    const query = new URLSearchParams(location.search);
    const fragment = new URLSearchParams(location.hash.slice(1));
    if (!query.has('token') && !fragment.has('token')) return;
    query.delete('token');
    navigate({ pathname: location.pathname, search: query.toString(), hash: '' },
      { replace: true, state: location.state });
  }, [location.pathname, location.search, location.hash, location.state, navigate]);

  async function checkSession() {
    if (checkingRef.current) return;
    checkingRef.current = true;
    setChecking(true); setSessionError(null);
    try { await reconcileRecoverySession(); }
    catch { setSessionError('Your password was updated, but we could not check your current session. Retry the session check; do not submit the reset again.'); }
    finally { checkingRef.current = false; setChecking(false); }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy.current || done || invalid || linkStatus !== 'valid' || remaining > 0) return;
    const failure = [validatePassword(password), validatePasswordConfirm(password, confirmPassword)].find((r) => !r.valid);
    if (failure) { setError(failure.message); return; }
    busy.current = true; setIsLoading(true); setError(null);
    try {
      await resetPassword(token, password);
      setDone(true); setPassword(''); setConfirmPassword(''); setToken('');
      // Non-secret success state survives the profile subtree remount when auth is cleared.
      navigate('/reset-password', { replace: true, state: { passwordResetComplete: true } });
      await checkSession();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed. Please retry.');
      if (err instanceof ApiError) {
        if ([400, 410].includes(err.status)) { setInvalid(true); setPassword(''); setConfirmPassword(''); setToken(''); }
        if (err.retryAfter) setCooldown({ seconds: err.retryAfter, at: Date.now() });
      }
    } finally { busy.current = false; setIsLoading(false); }
  }

  const unusable = !done && (!token || invalid);
  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Reset password</h1>
      {done ? <>
        <Alert variant="success">Password updated. {!checking && !sessionError && (isAuthenticated ? 'Your current account remains signed in.' : 'Please sign in.')}</Alert>
        {checking && <p role="status" className="mt-4">Checking your current session…</p>}
        {sessionError && <div className="mt-4"><Alert variant="error">{sessionError}</Alert>
          <Button type="button" isLoading={checking} onClick={() => { void checkSession(); }}>Retry session check</Button></div>}
        {!checking && !sessionError && <p className="mt-6 text-center text-[#9A9AA0]">
          <Link to={isAuthenticated ? '/dashboard' : '/login'} className="text-[#E5342A] hover:text-[#C62828]">
            {isAuthenticated ? 'Continue to your account' : 'Back to sign in'}
          </Link></p>}
      </> : unusable ? <>
        <Alert variant="error">This reset link is invalid, expired, or already used. Reopen your email link or request a new one.</Alert>
        <p className="mt-6 text-center"><Link to="/forgot-password" className="text-[#E5342A]">Request a new link</Link></p>
      </> : linkStatus === 'checking' ? <p role="status">Checking reset link…</p>
      : linkStatus === 'error' ? <>
        <Alert variant="error">Could not check this link. Please retry.</Alert>
        <Button type="button" onClick={() => { setLinkStatus('checking'); setLinkAttempt(value => value + 1); }}>Retry</Button>
      </> : <>
        <p className="text-[14px] text-[#9A9AA0] mb-8">Enter your new password</p>
        {error && <div className="mb-4"><Alert variant="error">{error}</Alert></div>}
        <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
          <FormField label="Password" name="password" autoComplete="new-password" type="password" required
            value={password} onChange={setPassword} validate={validatePassword} aria-describedby="reset-password-requirements" />
          <p id="reset-password-requirements" className="text-sm text-[#9A9AA0]">Use 8–128 characters. Spaces and passphrases are welcome; avoid common passwords.</p>
          <FormField label="Confirm password" name="confirm_password" autoComplete="new-password" type="password" required
            value={confirmPassword} onChange={setConfirmPassword} validate={(v) => validatePasswordConfirm(password, v)} />
          <Button type="submit" isLoading={isLoading} disabled={remaining > 0} className="w-full">
            {remaining > 0 ? `Try again in ${remaining}s` : 'Reset password'}
          </Button>
        </form>
        <p className="mt-6 text-center"><Link to="/forgot-password" className="text-[#E5342A]">Request a new link</Link></p>
      </>}
    </AuthLayout>
  );
}
