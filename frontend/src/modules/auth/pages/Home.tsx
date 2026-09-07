import { Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';

export function Home() {
  const { isAuthenticated, isRestoring } = useAuth();

  if (isRestoring) {
    return null;
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Navigate to="/login" replace />;
}
