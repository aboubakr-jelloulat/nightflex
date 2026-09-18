import type { AppModule } from '../../registry';
import { Search } from './pages/Search';

const searchModule: AppModule = {
  name: 'search',
  routes: [{ path: '/search', element: <Search /> }],
  navItems: [],
};

export default searchModule;
