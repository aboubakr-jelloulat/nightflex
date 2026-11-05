import { Navigate } from 'react-router-dom';
import { Dashboard } from './pages/Dashboard';
import type { AppModule } from '../../registry';

const dashboardModule: AppModule = {
  name: 'dashboard',
  routes: [
    { path: '/', element: <Navigate to="/dashboard" replace /> },
    { path: '/dashboard', element: <Dashboard /> },
  ],
  navItems: [{ label: 'Home', path: '/', requiresAuth: 'always' }],
};

export default dashboardModule;
