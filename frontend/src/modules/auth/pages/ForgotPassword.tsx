import { AuthLayout } from '../../../components/auth/AuthLayout';
import { useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { forgotPassword } from '../api';
import { ApiError } from '../../../lib/client';
import { useExpiry } from '../../../hooks/auth/useExpiry';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import { validateEmail } from '../../../lib/validation';

export function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState({ seconds: 0, at: Date.now() });
  const remaining = useExpiry(cooldown.seconds, cooldown.at);
  const busy = useRef(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy.current || remaining > 0) return;
    const validation = validateEmail(email);
    if (!validation.valid) { setError(validation.message); return; }
    busy.current = true;
    setIsLoading(true);
    setError(null);
    try {
      const result = await forgotPassword(email.trim());
      setSent(true);
      setCooldown({ seconds: result.resend_after, at: Date.now() });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed. Please retry.');
      if (err instanceof ApiError && err.retryAfter) setCooldown({ seconds: err.retryAfter, at: Date.now() });
    } finally { busy.current = false; setIsLoading(false); }
  }

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Reset password</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">Enter your email and we will send you a reset link</p>
      {sent && <div className="mb-4"><Alert variant="success">a reset link has been sent to your email</Alert></div>}
      {error && <div className="mb-4"><Alert variant="error">{error}</Alert></div>}
      <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
        <FormField label="Email" name="email" autoComplete="email" type="email" required value={email}
          onChange={(value) => { setEmail(value); setSent(false); }} validate={validateEmail} />
        <Button type="submit" isLoading={isLoading} disabled={remaining > 0} className="w-full">
          {remaining > 0 ? `Try again in ${remaining}s` : sent ? 'Send another link' : 'Send reset link'}
        </Button>
      </form>
      <p className="mt-6 text-center text-[#9A9AA0]">Remembered it?{' '}
        <Link to="/login" className="text-[#E5342A] hover:text-[#C62828]">Sign in</Link>
      </p>
    </AuthLayout>
  );
}
