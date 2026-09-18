import type { AppModule } from '../../registry';
import { Watch } from './pages/Watch';

const watchModule: AppModule = {
  name: 'watch',
  routes: [{ path: '/watch/:movieId', element: <Watch /> }],
  navItems: [],
};

export default watchModule;
