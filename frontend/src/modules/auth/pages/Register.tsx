import { useEffect, useRef, useState, type FormEvent } from 'react';
import { PolicyAgreement } from '../../legal/PolicyAgreement';
import { policyAcceptance } from '../../legal/policies';
import { Link, useNavigate, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { OAuthButtons, OAuthError } from '../../../components/auth/OAuthButtons';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import { RegistrationVerification } from '../../../components/auth/RegistrationVerification';
import { startRegistration, getRegistrationSession, type RegistrationSession } from '../api';
import {
  validateEmail,
  validateUsername,
  validatePassword,
  validateName,
  validatePasswordConfirm,
  type ValidationResult,
} from '../../../lib/validation';

export function Register() {
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    first_name: '',
    last_name: '',
    password: '',
    confirm_password: '',
  });
  const [isLoading, setIsLoading] = useState(false);
  const [policiesAccepted, setPoliciesAccepted] = useState(false);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { acceptSession, isAuthenticated } = useAuth();
  const [challenge, setChallenge] = useState<RegistrationSession | null>(null);
  const [restoring, setRestoring] = useState(true);
  const submitting = useRef(false);
  const mounted = useRef(false);
  const restore = useRef<Promise<RegistrationSession | null> | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (isAuthenticated) return;
    let active = true;
    restore.current ??= getRegistrationSession();
    void restore.current.then((session) => {
      if (!active || !session) return;
      setFormData({ ...session.registration, password: '', confirm_password: '' });
      setChallenge(session);
    }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : 'Could not restore registration. Please try again.');
    }).finally(() => { if (active) setRestoring(false); });
    return () => { active = false; };
  }, [isAuthenticated]);

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  function updateField(field: keyof typeof formData, value: string) {
    setFormData((prev) => ({ ...prev, [field]: value }));
  }

  function validationError(): string | null {
    const results: [string, ValidationResult][] = [
      ['First name', validateName(formData.first_name)],
      ['Last name', validateName(formData.last_name)],
      ['Username', validateUsername(formData.username)],
      ['Email', validateEmail(formData.email)],
      ['Password', validatePassword(formData.password)],
      ['Confirm password', validatePasswordConfirm(formData.password, formData.confirm_password)],
    ];
    const invalid = results.find(([, result]) => !result.valid);
    return invalid ? `${invalid[0]}: ${invalid[1].message}` : null;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting.current) return;
    if (!policiesAccepted) { setPolicyError('Please agree to the Terms of Service and acknowledge the Privacy Policy.'); return; }
    const invalid = validationError();
    if (invalid) { setError(invalid); return; }
    submitting.current = true;
    setIsLoading(true);
    setError(null);
    try {
      const session = await startRegistration({
        email: formData.email,
        username: formData.username,
        first_name: formData.first_name,
        last_name: formData.last_name,
        password: formData.password,
        ...policyAcceptance,
      });
      if (!mounted.current) return;
      setFormData((current) => ({ ...current, password: '', confirm_password: '' }));
      setChallenge(session);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      submitting.current = false;
      if (mounted.current) setIsLoading(false);
    }
  };

  if (restoring) return <AuthLayout pending />;
  if (challenge) return <AuthLayout>
    <RegistrationVerification key={challenge.csrf_token} session={challenge}
      onVerified={(tokens) => {
        if (!mounted.current) return;
        acceptSession(tokens); navigate('/dashboard', { replace: true });
      }}
      onBack={(destination, message, details) => {
        if (!mounted.current) return;
        setChallenge(null); setError(message ?? null);
        setFormData((current) => ({ ...current, ...details, password: '', confirm_password: '' }));
        if (destination === 'login') navigate('/login', { replace: true });
      }} />
  </AuthLayout>;

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Create account</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">Get started with Nightflex</p>


      <OAuthError />

      {error && (
        <div className="mb-4">
          <Alert variant="error">{error}</Alert>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <fieldset disabled={isLoading} className="space-y-[16px]">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <FormField
            label="First Name"
            name="first_name"
            required
            autoComplete="given-name"
            type="text"
            value={formData.first_name}
            onChange={(v) => updateField('first_name', v)}
            validate={validateName}
          />
          <FormField
            label="Last Name"
            name="last_name"
            required
            autoComplete="family-name"
            type="text"
            value={formData.last_name}
            onChange={(v) => updateField('last_name', v)}
            validate={validateName}
          />
        </div>
        <FormField
          label="Username"
          name="username"
          required
          autoComplete="username"
          type="text"
          value={formData.username}
          onChange={(v) => updateField('username', v)}
          validate={validateUsername}
        />
        <FormField
          label="Email"
          name="email"
          required
          autoComplete="email"
          type="email"
          value={formData.email}
          onChange={(v) => updateField('email', v)}
          validate={validateEmail}
        />
        <FormField
          label="Password"
          name="password"
          required
          autoComplete="new-password"
          type="password"
          aria-describedby="registration-password-requirements"
          value={formData.password}
          onChange={(v) => updateField('password', v)}
          validate={validatePassword}
        />
        <p id="registration-password-requirements" className="text-sm text-[#9A9AA0]">Use 8–128 characters. Spaces and passphrases are welcome; avoid common passwords.</p>
        <FormField
          label="Confirm password"
          name="confirm_password"
          required
          autoComplete="new-password"
          type="password"
          value={formData.confirm_password}
          onChange={(v) => updateField('confirm_password', v)}
          validate={(v) => validatePasswordConfirm(formData.password, v)}
        />
        <PolicyAgreement checked={policiesAccepted} error={policyError} disabled={isLoading}
          onChange={(value) => { setPoliciesAccepted(value); setPolicyError(null); }} />
        <Button type="submit" isLoading={isLoading} className="w-full">
          Continue
        </Button>
        </fieldset>
      </form>

      <OAuthButtons />

      <p className="mt-6 text-center text-[#9A9AA0]">
        Already have an account?{' '}
        <Link to="/login" className="text-[#E5342A] hover:text-[#C62828]">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
