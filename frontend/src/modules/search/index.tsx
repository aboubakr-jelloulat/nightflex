import type { AppModule } from '../../registry';
import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Search } from './pages/Search';

const searchModule: AppModule = {
  name: 'search',
  routes: [{ path: '/search', element: <ProtectedRoute />, children: [{ path: '', element: <Search /> }] }],
  navItems: [],
};

export default searchModule;
