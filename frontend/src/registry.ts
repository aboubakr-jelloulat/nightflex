import type { RouteObject } from 'react-router-dom';
import legalModule from './modules/legal';
import authModule from './modules/auth';
import dashboardModule from './modules/dashboard';
import profileModule from './modules/profile';
import browseModule from './modules/browse';
import watchModule from './modules/watch';
import searchModule from './modules/search';
// import discoveryModule from './modules/discovery';
// import socialModule from './modules/social';

export interface NavItem {
  label: string;
  path: string;
  requiresAuth: boolean | 'always';
}

export interface AppModule {
  name: string;
  routes: RouteObject[];
  navItems: NavItem[];
}

export const modules: AppModule[] = [
  authModule,
  legalModule,
  dashboardModule,
  profileModule,
  browseModule,
  watchModule,
  searchModule,
  // discoveryModule,
  // socialModule,
];

export function getVisibleNavItems(
  modules: AppModule[],
  isAuthenticated: boolean
): NavItem[] {
  return modules
    .flatMap((m) => m.navItems)
    .filter((item) => item.requiresAuth === 'always' || item.requiresAuth === isAuthenticated);
}
