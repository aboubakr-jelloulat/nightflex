import { useState, type FormEvent } from 'react';
import { Link, useNavigate, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthSplitLayout } from '../../../components/auth/AuthSplitLayout';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
import {
  validateUsername,
  type ValidationResult,
} from '../../../lib/validation';

export function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  function validateAll(): boolean {
    const results: ValidationResult[] = [
      validateUsername(username),
      password ? { valid: true, message: '' } : { valid: false, message: 'Password is required' },
    ];
    return results.every((r) => r.valid);
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validateAll()) {
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      await login(username, password);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthSplitLayout>
      <div className="w-full max-w-[520px]">
        <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Welcome back</h1>
        <p className="text-[14px] text-[#9A9AA0] mb-8">Sign in to your account</p>

        {error && (
          <div className="mb-4">
            <Alert variant="error">{error}</Alert>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
          <FormField
            label="Username"
            type="text"
            value={username}
            onChange={setUsername}
            validate={validateUsername}
          />
          <FormField
            label="Password"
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

        <p className="mt-6 text-center text-[#9A9AA0]">
          Don't have an account?{' '}
          <Link to="/register" className="text-[#E5342A] hover:text-[#C62828]">
            Sign up
          </Link>
        </p>
      </div>
    </AuthSplitLayout>
  );
}
