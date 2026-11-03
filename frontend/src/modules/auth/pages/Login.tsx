import { useEffect, useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { TwoFactorChallengeForm } from '../../../components/auth/TwoFactorChallengeForm';
import type { TwoFactorChallenge } from '../api';
import { getDeletionStatus } from '../../profile/api';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { OAuthButtons, OAuthError } from '../../../components/auth/OAuthButtons';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import {
  validateLoginIdentifier,
  type ValidationResult,
} from '../../../lib/validation';

export function Login() {
  const location = useLocation();
  const notice = typeof location.state?.message === 'string' ? location.state.message : null;
  const [challenge, setChallenge] = useState<TwoFactorChallenge | null>(null);
  const [emailUpdated] = useState(() => {
    try { return sessionStorage.getItem('nightflex:email-updated') === '1'; }
    catch { return false; }
  });
  const [deletionUnconfirmed] = useState(() => {
    try { return sessionStorage.getItem('nightflex:deletion-unconfirmed') === '1'; }
    catch { return false; }
  });
  const [accountDeleted] = useState(() => {
    try { return sessionStorage.getItem('nightflex:account-deleted') === '1'; }
    catch { return false; }
  });
  useEffect(() => {
    try {
      sessionStorage.removeItem('nightflex:account-deleted');
      sessionStorage.removeItem('nightflex:deletion-unconfirmed');
      sessionStorage.removeItem('nightflex:email-updated');
    } catch { /* Storage can be unavailable. */ }
  }, []);
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { login, isAuthenticated, acceptSession } = useAuth();
  const [destination, setDestination] = useState<string | null>(null);
  useEffect(() => {
    if (!isAuthenticated) { setDestination(null); return; }
    let active = true;
    void getDeletionStatus().then(status => {
      if (active) setDestination(status.cleanup_pending ? '/profile' : '/dashboard');
    }).catch(() => { if (active) setDestination('/profile'); });
    return () => { active = false; };
  }, [isAuthenticated]);

  if (isAuthenticated) {
    return destination ? <Navigate to={destination} replace /> : <AuthLayout><p role="status">Checking your account…</p></AuthLayout>;
  }

  if (challenge) return <AuthLayout><TwoFactorChallengeForm key={challenge.challenge_token} challenge={challenge}
    onVerified={acceptSession} onCancel={() => { setChallenge(null); setError(null); setPassword(''); }} /></AuthLayout>;

  function validateAll(): boolean {
    const results: ValidationResult[] = [
      validateLoginIdentifier(identifier),
      password ? { valid: true, message: '' } : { valid: false, message: 'Password is required' },
    ];
    return results.every((r) => r.valid);
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validateAll()) {
      setError(validateLoginIdentifier(identifier).message || 'Password is required');
      const field = e.currentTarget.querySelector<HTMLInputElement>(!validateLoginIdentifier(identifier).valid ? '[name="identifier"]' : '[name="password"]');
      field?.focus();
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const result = await login(identifier.trim(), password);
      setPassword('');
      if (result) setChallenge(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Sign in</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">Sign in to your account</p>

      {deletionUnconfirmed && <div className="mb-4"><Alert variant="error">Deletion could not be confirmed. Sign in to check your account and retry any remaining cleanup.</Alert></div>}
      {accountDeleted && <div className="mb-4"><Alert variant="success">Your account has been permanently deleted.</Alert></div>}
      {(notice || emailUpdated) && <div className="mb-4"><Alert variant="success">{notice || 'Email updated. Sign in again to continue.'}</Alert></div>}

      <OAuthError />

      {error && (
        <div className="mb-4">
          <Alert variant="error">{error}</Alert>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
        <FormField
          label="Email or username"
          name="identifier"
          required
          autoComplete="username"
          type="text"
          value={identifier}
          onChange={setIdentifier}
          validate={validateLoginIdentifier}
        />
        <FormField
          label="Password"
          name="password"
          required
          autoComplete="current-password"
          type="password"
          value={password}
          onChange={setPassword}
          validate={(v) => (v ? { valid: true, message: '' } : { valid: false, message: 'Password is required' })}
        />
        <div className="text-right -mt-2">
          <Link
            to="/forgot-password"
            className="text-[13px] text-[#9A9AA0] hover:text-[#E5342A]"
          >
            Forgot password?
          </Link>
        </div>
        <Button type="submit" isLoading={isLoading} className="w-full">
          Sign In
        </Button>
      </form>

      <OAuthButtons />

      <p className="mt-6 text-center text-[#9A9AA0]">
        Don't have an account?{' '}
        <Link to="/register" className="text-[#E5342A] hover:text-[#C62828]">
          Sign up
        </Link>
      </p>
    </AuthLayout>
  );
}
