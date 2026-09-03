import type { RouteObject } from 'react-router-dom';
import { Home } from './pages/Home';
import { Login } from './pages/Login';
import { Register } from './pages/Register';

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
  ],
  navItems: [
    { label: 'Login', path: '/login', requiresAuth: false },
    { label: 'Register', path: '/register', requiresAuth: false },
  ],
};

export default authModule;
