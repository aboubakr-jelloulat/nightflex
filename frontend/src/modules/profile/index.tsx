import { ProtectedRoute } from '../../components/auth/ProtectedRoute';
import { Profile } from './pages/Profile';
import type { AppModule } from '../../registry';

const profileModule: AppModule = {
  name: 'profile',
  routes: [
    {
      path: '/profile',
      element: <ProtectedRoute />,
      children: [{ path: '', element: <Profile /> }],
    },
  ],
  navItems: [
    { label: 'Profile', path: '/profile', requiresAuth: true },
  ],
};

export default profileModule;
