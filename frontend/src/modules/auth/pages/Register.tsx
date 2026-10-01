import { useState, type FormEvent } from 'react';
import { Link, useNavigate, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthSplitLayout } from '../../../components/auth/AuthSplitLayout';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { Alert } from '../../../components/auth/Alert';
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
  const [error, setError] = useState<string | null>(null);
  const { register, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  function updateField(field: keyof typeof formData, value: string) {
    setFormData((prev) => ({ ...prev, [field]: value }));
  }

  function validateAll(): boolean {
    const results: ValidationResult[] = [
      validateName(formData.first_name),
      validateName(formData.last_name),
      validateUsername(formData.username),
      validateEmail(formData.email),
      validatePassword(formData.password),
      validatePasswordConfirm(formData.password, formData.confirm_password),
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
      await register({
        email: formData.email,
        username: formData.username,
        first_name: formData.first_name,
        last_name: formData.last_name,
        password: formData.password,
      });
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthSplitLayout>
      <div className="w-full max-w-[520px]">
        <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Create account</h1>
        <p className="text-[14px] text-[#9A9AA0] mb-8">Get started with Nightflex</p>

        {error && (
          <div className="mb-4">
            <Alert variant="error">{error}</Alert>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="space-y-[16px]">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField
              label="First Name"
              type="text"
              value={formData.first_name}
              onChange={(v) => updateField('first_name', v)}
              validate={validateName}
            />
            <FormField
              label="Last Name"
              type="text"
              value={formData.last_name}
              onChange={(v) => updateField('last_name', v)}
              validate={validateName}
            />
          </div>
          <FormField
            label="Username"
            type="text"
            value={formData.username}
            onChange={(v) => updateField('username', v)}
            validate={validateUsername}
          />
          <FormField
            label="Email"
            type="email"
            value={formData.email}
            onChange={(v) => updateField('email', v)}
            validate={validateEmail}
          />
          <FormField
            label="Password"
            type="password"
            value={formData.password}
            onChange={(v) => updateField('password', v)}
            validate={validatePassword}
          />
          <FormField
            label="Confirm password"
            type="password"
            value={formData.confirm_password}
            onChange={(v) => updateField('confirm_password', v)}
            validate={(v) => validatePasswordConfirm(formData.password, v)}
          />
          <Button type="submit" isLoading={isLoading} className="w-full">
            Create Account
          </Button>
        </form>

        <p className="mt-6 text-center text-[#9A9AA0]">
          Already have an account?{' '}
          <Link to="/login" className="text-[#E5342A] hover:text-[#C62828]">
            Sign in
          </Link>
        </p>
      </div>
    </AuthSplitLayout>
  );
}
