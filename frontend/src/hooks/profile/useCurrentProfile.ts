import { useContext } from 'react';
import { CurrentProfileContext } from '../../contexts/profile/CurrentProfileContext';

export function useCurrentProfile() {
  const context = useContext(CurrentProfileContext);
  if (!context) throw new Error('useCurrentProfile must be used within a CurrentProfileProvider');
  return context;
}
