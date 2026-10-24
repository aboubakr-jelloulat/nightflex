import { Browse } from './pages/Browse';
import type { AppModule } from '../../registry';
import { ProtectedRoute } from '../../components/auth/ProtectedRoute';

const browseModule: AppModule = {
  name: 'browse',
  routes: [{ path: '/browse', element: <ProtectedRoute />, children: [{ path: '', element: <Browse /> }] }],
  navItems: [{ label: 'Browse', path: '/browse', requiresAuth: 'always' }],
};

export default browseModule;
