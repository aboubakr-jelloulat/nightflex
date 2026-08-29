import type { RouteObject } from 'react-router-dom';
import { Home } from './pages/Home';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { Dashboard } from './pages/Dashboard';
import { ProtectedRoute } from '../../shell/components/ProtectedRoute';

export interface NavItem {
  label: string;
  path: string;
  requiresAuth: boolean;
}

export interface AuthModule {
  name: string;
  routes: RouteObject[];
  navItems: NavItem[];
}

const authModule: AuthModule = {
  name: 'auth',
  routes: [
    { path: '/', element: <Home /> },
    { path: '/login', element: <Login /> },
    { path: '/register', element: <Register /> },
    {
      element: <ProtectedRoute />,
      children: [
        { path: '/dashboard', element: <Dashboard /> },
      ],
    },
  ],
  navItems: [
    { label: 'Dashboard', path: '/dashboard', requiresAuth: true },
    { label: 'Login', path: '/login', requiresAuth: false },
    { label: 'Register', path: '/register', requiresAuth: false },
  ],
};

export default authModule;
