import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { ForgotPassword } from './pages/ForgotPassword';
import { ResetPassword } from './pages/ResetPassword';
import { GoogleComplete } from './pages/GoogleComplete';
import { Home } from './pages/Home';
import type { AppModule } from '../../registry';

const authModule: AppModule = {
  name: 'auth',
  routes: [
    { path: '/', element: <Home /> },
    { path: '/login', element: <Login /> },
    { path: '/register', element: <Register /> },
    { path: '/forgot-password', element: <ForgotPassword /> },
    { path: '/reset-password', element: <ResetPassword /> },
    { path: '/auth/google/complete', element: <GoogleComplete /> },
  ],
  navItems: [
    { label: 'Login', path: '/login', requiresAuth: false },
    { label: 'Register', path: '/register', requiresAuth: false },
  ],
};

export default authModule;
