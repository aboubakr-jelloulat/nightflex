import { Link } from 'react-router-dom';
import { useAuth } from '../../../shell/hooks/useAuth';
import { Button } from '../../../shell/components/Button';

export function Home() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="text-center py-16">
      <h1 className="text-4xl font-bold text-gray-900 mb-4">Welcome to Nightflex</h1>
      <p className="text-lg text-gray-600 mb-8">
        A modern authentication service with JWT tokens.
      </p>

      {isAuthenticated ? (
        <Link to="/dashboard">
          <Button>Go to Dashboard</Button>
        </Link>
      ) : (
        <div className="flex justify-center gap-4">
          <Link to="/login">
            <Button variant="secondary">Login</Button>
          </Link>
          <Link to="/register">
            <Button>Register</Button>
          </Link>
        </div>
      )}

      <div className="mt-16 grid grid-cols-1 md:grid-cols-3 gap-6 text-left">
        <div className="p-6 bg-gray-50 rounded-lg">
          <h3 className="font-semibold text-gray-900 mb-2">Secure</h3>
          <p className="text-gray-600 text-sm">Argon2id password hashing with JWT access tokens.</p>
        </div>
        <div className="p-6 bg-gray-50 rounded-lg">
          <h3 className="font-semibold text-gray-900 mb-2">Fast</h3>
          <p className="text-gray-600 text-sm">Stateless JWT authentication with no database lookups.</p>
        </div>
        <div className="p-6 bg-gray-50 rounded-lg">
          <h3 className="font-semibold text-gray-900 mb-2">Simple</h3>
          <p className="text-gray-600 text-sm">Clean API with register, login, and logout endpoints.</p>
        </div>
      </div>
    </div>
  );
}
