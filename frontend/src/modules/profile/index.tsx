import type { RouteObject } from 'react-router-dom';
import { ProtectedRoute } from '../../shell/components/ProtectedRoute';
import { Profile } from './pages/Profile';

export interface ProfileNavItem {
  label: string;
  path: string;
  requiresAuth: boolean;
}

export interface ProfileModule {
  name: string;
  routes: RouteObject[];
  navItems: ProfileNavItem[];
}

const profileModule: ProfileModule = {
  name: 'profile',
  routes: [
    {
      path: '/profile',
      element: <ProtectedRoute />,
      children: [{ index: true, element: <Profile /> }],
    },
  ],
  navItems: [
    { label: 'Profile', path: '/profile', requiresAuth: true },
  ],
};

export default profileModule;
