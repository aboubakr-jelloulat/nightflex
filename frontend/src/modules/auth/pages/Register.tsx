import { useState, type FormEvent } from 'react';
import { Link, useNavigate, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { Button } from '../../../components/auth/Button';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';

export function Register() {
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    first_name: '',
    last_name: '',
    password: '',
  });
  const [isLoading, setIsLoading] = useState(false);
  const { register, error, clearError, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    clearError();
    try {
      await register(formData);
      navigate('/dashboard');
    } catch {
      // Error is handled by AuthContext
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="w-full max-w-[520px] mx-auto">
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-1">Create account</h1>
      <p className="text-[14px] text-[#9A9AA0] mb-8">Get started with Nightflex</p>

      {error && (
        <div className="mb-4">
          <Alert variant="error">{error}</Alert>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-[16px]">
        <Input
          label="First Name"
          type="text"
          name="first_name"
          value={formData.first_name}
          onChange={handleChange}
          required
          minLength={1}
          maxLength={50}
        />
        <Input
          label="Last Name"
          type="text"
          name="last_name"
          value={formData.last_name}
          onChange={handleChange}
          required
          minLength={1}
          maxLength={50}
        />
        <Input
          label="Username"
          type="text"
          name="username"
          value={formData.username}
          onChange={handleChange}
          required
          minLength={3}
          maxLength={50}
          pattern="^[a-zA-Z][a-zA-Z0-9_]*$"
          title="Must start with a letter and contain only letters, digits, and underscores"
        />
        <Input
          label="Email"
          type="email"
          name="email"
          value={formData.email}
          onChange={handleChange}
          required
        />
        <Input
          label="Password"
          type="password"
          name="password"
          value={formData.password}
          onChange={handleChange}
          required
          minLength={8}
          maxLength={128}
          title="Must contain uppercase, lowercase, digit, and special character"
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
  );
}
