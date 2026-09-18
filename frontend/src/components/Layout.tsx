import { Outlet, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/auth/useAuth';
import { modules, getVisibleNavItems } from '../registry';
import { ProfileDropdown } from './auth/ProfileDropdown';

export function Layout() {
  const { isAuthenticated } = useAuth();

  const navItems = getVisibleNavItems(modules, isAuthenticated);
  const { pathname } = useLocation();
  const splitPages = ['/login', '/register'];
  const isSplit = splitPages.includes(pathname);

  return (
    <div className="min-h-screen flex flex-col bg-[#0A0A0B]">
      <nav className="w-full h-[52px] bg-[#0A0A0B] border-b border-[#202024]">
        <div className="max-w-[1440px] mx-auto px-5 sm:px-10 h-full flex items-center justify-between">
          <Link to="/" className="nightflex-logo text-[21px] text-[#F12637]">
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
            {isAuthenticated && <ProfileDropdown />}
          </div>
        </div>
      </nav>

      <main className={isSplit ? 'flex-1 w-full min-h-0 flex flex-col' : 'flex-1 max-w-[1280px] mx-auto w-full px-4 sm:px-6 py-14'}>
        <Outlet />
      </main>

      <footer className="border-t border-[#232326] py-4 text-center text-[#8A8A8E] text-sm">
        &copy; 2026 Nightflex
      </footer>
    </div>
  );
}
