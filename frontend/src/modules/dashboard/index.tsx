import type { RouteObject } from 'react-router-dom';
import { ProtectedRoute } from '../../shell/components/ProtectedRoute';
import { Dashboard } from './pages/Dashboard';
import type { NavItem, DashboardModule } from './types';

export type { NavItem };

const dashboardModule: DashboardModule = {
  name: 'dashboard',
  routes: [
    {
      path: '/dashboard',
      element: <ProtectedRoute />,
      children: [{ index: true, element: <Dashboard /> }],
    },
  ] as RouteObject[],
  navItems: [
    { label: 'Dashboard', path: '/dashboard', requiresAuth: true },
  ],
};

export default dashboardModule;
