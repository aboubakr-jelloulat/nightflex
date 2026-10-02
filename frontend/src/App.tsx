import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './contexts/auth/AuthContext';
import { CurrentProfileProvider } from './contexts/profile/CurrentProfileProvider';
import { useAuth } from './hooks/auth/useAuth';
import { Layout } from './components/Layout';
import { modules } from './registry';

function AppRoutes() {
  const { isRestoring } = useAuth();

  if (isRestoring) {
    return null;
  }

  const allRoutes = modules.flatMap((m) => m.routes);

  return (
    <Routes>
      <Route element={<Layout />}>
        {allRoutes.map((route, i) => (
          <Route key={i} path={route.path} element={route.element}>
            {route.children?.map((child, j) => (
              <Route key={j} path={child.path} element={child.element} />
            ))}
          </Route>
        ))}
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <CurrentProfileProvider>
          <AppRoutes />
        </CurrentProfileProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
