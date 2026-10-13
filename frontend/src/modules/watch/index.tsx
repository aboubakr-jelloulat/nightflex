import type { AppModule } from '../../registry';
import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Watch } from './pages/Watch';

/**
 * ProtectedRoute : Ensures that only authenticated users can access the watch page
 * 
 */
const watchModule: AppModule = {
  name: 'watch',
  routes: [{ path: '/watch/:movieId', element: <ProtectedRoute />, children: [{ path: '', element: <Watch /> }] }],
  navItems: [],
};

export default watchModule;
