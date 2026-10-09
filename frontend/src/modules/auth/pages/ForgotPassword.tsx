import { AuthLayout } from '../../../components/auth/AuthLayout';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { forgotPassword } from '../api';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import { validateEmail } from '../../../lib/validation';

export function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!validateEmail(email).valid) {
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      await forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed');
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Reset password</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">
        Enter your email and we will send you a reset link
      </p>

      {sent ? (
        <Alert variant="success">
          a reset link has been sent to your email
        </Alert>
      ) : (
        <>
          {error && (
            <div className="mb-4">
              <Alert variant="error">{error}</Alert>
            </div>
          )}
          <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
            <FormField
              label="Email"
              name="email"
              autoComplete="email"
              type="email"
              value={email}
              onChange={setEmail}
              validate={validateEmail}
            />
            <Button type="submit" isLoading={isLoading} className="w-full">
              Send reset link
            </Button>
          </form>
        </>
      )}

      <p className="mt-6 text-center text-[#9A9AA0]">
        Remembered it?{' '}
        <Link to="/login" className="text-[#E5342A] hover:text-[#C62828]">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
