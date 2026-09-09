import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Dashboard } from './pages/Dashboard';
import type { AppModule } from '../../registry';

const dashboardModule: AppModule = {
  name: 'dashboard',
  routes: [
    {
      path: '/dashboard',
      element: <ProtectedRoute />,
      children: [{ path: '', element: <Dashboard /> }],
    },
  ],
  navItems: [],
};

export default dashboardModule;
