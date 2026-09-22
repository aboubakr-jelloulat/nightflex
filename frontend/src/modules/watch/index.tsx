import type { AppModule } from '../../registry';
import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Watch } from './pages/Watch';

const watchModule: AppModule = {
  name: 'watch',
  routes: [{ path: '/watch/:movieId', element: <ProtectedRoute />, children: [{ path: '', element: <Watch /> }] }],
  navItems: [],
};

export default watchModule;
