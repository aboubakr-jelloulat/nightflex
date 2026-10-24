import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './contexts/auth/AuthContext';
import { CurrentProfileProvider } from './contexts/profile/CurrentProfileProvider';
import { SessionBoundary } from './components/auth/SessionBoundary';
import { Layout } from './components/Layout';
import { NotFound } from './components/NotFound';
import { modules } from './registry';

function AppRoutes() {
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
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <SessionBoundary>
        <CurrentProfileProvider>
          <AppRoutes />
        </CurrentProfileProvider>
        </SessionBoundary>
      </AuthProvider>
    </BrowserRouter>
  );
}
