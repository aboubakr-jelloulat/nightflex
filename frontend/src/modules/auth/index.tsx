import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { ForgotPassword } from './pages/ForgotPassword';
import { ResetPassword } from './pages/ResetPassword';
import { OAuthComplete } from './pages/OAuthComplete';
import { oauthProviderOrder } from './providers';
import type { AppModule } from '../../registry';

const authModule: AppModule = {
  name: 'auth',
  routes: [
    { path: '/', element: <Home /> },
    { path: '/login', element: <Login /> },
    { path: '/register', element: <Register /> },
    { path: '/forgot-password', element: <ForgotPassword /> },
    { path: '/reset-password', element: <ResetPassword /> },
    ...oauthProviderOrder.map((provider) => ({
      path: `/auth/${provider}/complete`, element: <OAuthComplete key={provider} provider={provider} />,
    })),
  ],
  navItems: [
    { label: 'Login', path: '/login', requiresAuth: false },
    { label: 'Register', path: '/register', requiresAuth: false },
  ],
};

export default authModule;
