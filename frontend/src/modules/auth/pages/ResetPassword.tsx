import { AuthLayout } from '../../../components/auth/AuthLayout';
import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { resetPassword } from '../api';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import {
  validatePassword,
  validatePasswordConfirm,
  type ValidationResult,
} from '../../../lib/validation';

export function ResetPassword() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') ?? '';
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  function validateAll(): boolean {
    const results: ValidationResult[] = [
      validatePassword(password),
      validatePasswordConfirm(password, confirmPassword),
    ];
    return results.every((r) => r.valid);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!validateAll()) {
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      await resetPassword(token, password);
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed');
    } finally {
      setIsLoading(false);
    }
  }

  if (!token) {
    return (
      <AuthLayout>
        <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Reset password</h1>
        <Alert variant="error">This reset link is invalid. Request a new one.</Alert>
        <p className="mt-6 text-center text-[#9A9AA0]">
          <Link to="/forgot-password" className="text-[#E5342A] hover:text-[#C62828]">
            Request a new link
          </Link>
        </p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Reset password</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">
        Enter your new password
      </p>

      {done ? (
        <Alert variant="success">
          Password updated. Please sign in.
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
              label="Password"
              name="password"
              autoComplete="new-password"
              type="password"
              value={password}
              onChange={setPassword}
              validate={validatePassword}
            />
            <FormField
              label="Confirm password"
              name="confirm_password"
              autoComplete="new-password"
              type="password"
              value={confirmPassword}
              onChange={setConfirmPassword}
              validate={(v) => validatePasswordConfirm(password, v)}
            />
            <Button type="submit" isLoading={isLoading} className="w-full">
              Reset password
            </Button>
          </form>
        </>
      )}

      {done && (
        <p className="mt-6 text-center text-[#9A9AA0]">
          <Link to="/login" className="text-[#E5342A] hover:text-[#C62828]">
            Back to sign in
          </Link>
        </p>
      )}
    </AuthLayout>
  );
}