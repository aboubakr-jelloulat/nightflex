import { Home } from './pages/Home';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import type { AppModule } from '../../registry';

const authModule: AppModule = {
  name: 'auth',
  routes: [
    { path: '/', element: <Home /> },
    { path: '/login', element: <Login /> },
    { path: '/register', element: <Register /> },
  ],
  navItems: [
    { label: 'Login', path: '/login', requiresAuth: false },
    { label: 'Register', path: '/register', requiresAuth: false },
  ],
};

export default authModule;
