import { useAuth } from '../../../shell/hooks/useAuth';
import { Button } from '../../../shell/components/Button';

export function Dashboard() {
  const { isAuthenticated, accessToken } = useAuth();

  const decodeToken = (token: string) => {
    try {
      const payload = token.split('.')[1];
      return JSON.parse(atob(payload));
    } catch {
      return null;
    }
  };

  const tokenPayload = accessToken ? decodeToken(accessToken) : null;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>

      <div className="bg-green-50 border border-green-200 rounded-lg p-4">
        <p className="text-green-800">You are logged in!</p>
      </div>

      {tokenPayload && (
        <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
          <h2 className="font-semibold text-gray-900 mb-2">Token Info</h2>
          <dl className="space-y-1 text-sm">
            <div className="flex gap-2">
              <dt className="text-gray-500">User ID:</dt>
              <dd className="text-gray-900 font-mono">{tokenPayload.sub}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-gray-500">Issuer:</dt>
              <dd className="text-gray-900">{tokenPayload.iss}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-gray-500">Audience:</dt>
              <dd className="text-gray-900">{tokenPayload.aud}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-gray-500">Expires:</dt>
              <dd className="text-gray-900">
                {new Date(tokenPayload.exp * 1000).toLocaleString()}
              </dd>
            </div>
          </dl>
        </div>
      )}

      {!isAuthenticated && (
        <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
          <p className="text-yellow-800">
            Your access token has expired. Please login again.
          </p>
          <Button className="mt-2" onClick={() => window.location.href = '/login'}>
            Login Again
          </Button>
        </div>
      )}
    </div>
  );
}
