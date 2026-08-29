import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './shell/contexts/AuthContext';
import { Layout } from './shell/components/Layout';
import { modules } from './registry';

export default function App() {
  const allRoutes = modules.flatMap((m) => m.routes);

  return (
    <BrowserRouter>
      <AuthProvider>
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
      </AuthProvider>
    </BrowserRouter>
  );
}
