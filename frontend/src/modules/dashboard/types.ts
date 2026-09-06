import type { RouteObject } from 'react-router-dom';

export interface NavItem {
  label: string;
  path: string;
  requiresAuth: boolean;
}

export interface DashboardModule {
  name: string;
  routes: RouteObject[];
  navItems: NavItem[];
}
