import type { AppModule } from '../../registry';
import { LegalPage } from './LegalPage';

const legalModule: AppModule = {
  name: 'legal',
  routes: [
    { path: '/terms-of-service', element: <LegalPage document="terms" /> },
    { path: '/privacy-policy', element: <LegalPage document="privacy" /> },
  ],
  navItems: [],
};
export default legalModule;
