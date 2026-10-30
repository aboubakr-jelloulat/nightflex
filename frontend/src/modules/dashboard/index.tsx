import { Dashboard } from './pages/Dashboard';
import type { AppModule } from '../../registry';

const dashboardModule: AppModule = {
  name: 'dashboard',
  routes: [
    { path: '/', element: <Dashboard /> },
    { path: '/dashboard', element: <Dashboard /> },
  ],
  navItems: [{ label: 'Home', path: '/', requiresAuth: 'always' }],
};

export default dashboardModule;
