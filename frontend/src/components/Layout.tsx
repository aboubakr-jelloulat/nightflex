import { Outlet, Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/auth/useAuth';
import { modules, getVisibleNavItems } from '../registry';

export function Layout() {
  const { isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();

  const navItems = getVisibleNavItems(modules, isAuthenticated);
  const { pathname } = useLocation();
  const splitPages = ['/login', '/register'];
  const isSplit = splitPages.includes(pathname);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#0A0A0B]">
      <nav className="w-full h-[72px] bg-[#0A0A0B] border-b border-[#2A2A2E]">
        <div className="max-w-full mx-auto px-6 h-full flex items-center justify-between">
          <Link to="/" className="text-[28px] font-bold text-[#E5342A] tracking-wider">
            Nightflex
          </Link>
          <div className="flex items-center gap-5">
            {navItems.map((item) => (
              <Link
                key={item.path}
                to={item.path}
                className="text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors"
              >
                {item.label}
              </Link>
            ))}
            {isAuthenticated && (
              <button
                type="button"
                onClick={handleLogout}
                className="text-[15px] text-[#9A9AA0] hover:text-[#F5F5F5] transition-colors cursor-pointer"
              >
                Logout
              </button>
            )}
          </div>
        </div>
      </nav>

      <main className={isSplit ? 'flex-1 w-full min-h-0 flex flex-col' : 'flex-1 max-w-4xl mx-auto w-full px-6 py-8'}>
        <Outlet />
      </main>

      <footer className="border-t border-[#232326] py-4 text-center text-[#8A8A8E] text-sm">
        &copy; 2026 Nightflex
      </footer>
    </div>
  );
}
