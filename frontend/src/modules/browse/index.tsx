import { Browse } from './pages/Browse';
import type { AppModule } from '../../registry';

const browseModule: AppModule = {
  name: 'browse',
  routes: [{ path: '/browse', element: <Browse /> }],
  navItems: [{ label: 'Browse', path: '/browse', requiresAuth: true }],
};

export default browseModule;
