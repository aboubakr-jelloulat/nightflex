import { Outlet, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/auth/useAuth';
import { modules, getVisibleNavItems } from '../registry';
import { ProfileDropdown } from './auth/ProfileDropdown';
import { oauthProviderOrder } from '../modules/auth/providers';

export function Layout() {
  const { isAuthenticated } = useAuth();

  const navItems = getVisibleNavItems(modules, isAuthenticated);
  const { pathname } = useLocation();
  const authPages = ['/login', '/register', '/forgot-password', '/reset-password', '/profile',
    ...oauthProviderOrder.map((provider) => `/auth/${provider}/complete`)];
  const isAuthPage = authPages.includes(pathname);
  const primaryNavigation = navItems.filter((item) => item.label === 'Home' || item.label === 'Browse');
  const accountNavigation = navItems.filter((item) => item.label !== 'Home' && item.label !== 'Browse');
  const isActive = (path: string) => path === '/' ? pathname === '/' || pathname === '/dashboard' : pathname.startsWith(path);

  return (
    <div className="min-h-screen flex flex-col bg-[#0A0A0B]">
      <nav className="relative z-50 w-full border-y border-[#E51D2D]/25 bg-[#0B0C10]/95 shadow-[0_8px_28px_rgba(0,0,0,.18)] backdrop-blur-xl">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-10 min-h-[68px] sm:min-h-[72px] flex items-center justify-between gap-2 sm:gap-4">
          <div className="flex min-w-0 items-center gap-2 sm:gap-7">
            <Link to="/" className="nightflex-logo shrink-0 text-[14px] min-[421px]:text-[16px] sm:text-[21px] text-[#F12637]">
              Nightflex
            </Link>
            <div className="flex min-w-0 items-center gap-0.5 sm:gap-2">
              {primaryNavigation.map((item) => (
                <Link
                  key={item.path}
                  to={item.path}
                  aria-current={isActive(item.path) ? 'page' : undefined}
                  className={isActive(item.path) ? 'rounded-md bg-white/8 px-1 max-[420px]:text-[11px] min-[421px]:px-2 sm:px-3 py-2 text-[12px] sm:text-[14px] font-semibold text-[#F5F4F1] shadow-[inset_0_-1px_0_#E51D2D] transition-colors' : 'rounded-md px-1 max-[420px]:text-[11px] min-[421px]:px-2 sm:px-3 py-2 text-[12px] sm:text-[14px] text-[#979AAA] hover:bg-white/5 hover:text-[#F5F4F1] transition-colors'}
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-1 sm:gap-3">
            {accountNavigation.map((item) => (
              <Link
                key={item.path}
                to={item.path}
                aria-current={isActive(item.path) ? 'page' : undefined}
                className={item.label === 'Register' ? 'rounded-lg bg-[#E51D2D] px-2 sm:px-5 py-2 sm:py-2.5 text-[12px] sm:text-[15px] font-bold text-white shadow-[0_6px_16px_rgba(229,29,45,.2)] hover:bg-[#F23545] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#F5F4F1] transition-colors' : 'rounded-md px-1 max-[420px]:text-[12px] sm:px-2 py-2 text-[13px] sm:text-[14px] text-[#B7B9C3] hover:bg-white/5 hover:text-[#F5F4F1] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#E51D2D] transition-colors'}
              >
                {item.label}
              </Link>
            ))}
            {isAuthenticated && <ProfileDropdown />}
          </div>
        </div>
      </nav>

      <main className={isAuthPage ? 'flex-1 w-full min-h-0 flex flex-col' : 'flex-1 max-w-[1280px] mx-auto w-full px-4 sm:px-6 py-14'}>
        <Outlet />
      </main>

      <footer className="border-t border-[#232326] py-4 text-center text-[#8A8A8E] text-sm">
        <p>&copy; 2026 Nightflex</p>
        <nav aria-label="Legal" className="mt-2 flex flex-wrap justify-center gap-4 px-4">
          <Link to="/terms-of-service" className="underline underline-offset-4 hover:text-white focus-visible:outline-2 focus-visible:outline-white">Terms of Service</Link>
          <Link to="/privacy-policy" className="underline underline-offset-4 hover:text-white focus-visible:outline-2 focus-visible:outline-white">Privacy Policy</Link>
        </nav>
      </footer>
    </div>
  );
}
