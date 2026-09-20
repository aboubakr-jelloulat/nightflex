import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Profile } from './pages/Profile';
import { PublicProfile } from './pages/PublicProfile';
import type { AppModule } from '../../registry';

const profileModule: AppModule = {
  name: 'profile',
  routes: [
    {
      path: '/profile',
      element: <ProtectedRoute />,
      children: [{ path: '', element: <Profile /> }],
    },
    {
      path: '/users/:username',
      element: <ProtectedRoute />,
      children: [{ path: '', element: <PublicProfile /> }],
    },
  ],
  navItems: [],
};

export default profileModule;
