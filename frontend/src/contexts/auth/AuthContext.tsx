import { createContext, useState, useCallback, useEffect, useRef, type ReactNode } from 'react';
import * as api from '../../modules/auth/api';
import { setAuthClientHandlers, removeLegacyStreamWorker, invalidateSessionRequests, RefreshError,
  confirmAcceptedSession, hasPendingLogout, hasSessionHint } from '../../lib/client';

type SessionState = 'restoring' | 'authenticated' | 'anonymous' | 'unavailable' | 'logout-pending';
interface AuthContextType {
  accessToken: string | null;
  isAuthenticated: boolean;
  isRestoring: boolean;
  sessionState: SessionState;
  sessionError: string | null;
  sessionBusy: boolean;
  retrySession: () => Promise<void>;
  login: (identifier: string, password: string) => Promise<api.TwoFactorChallenge | null>;
  logout: () => Promise<void>;
  clearSession: () => void;
  acceptSession: (tokens: api.TokenResponse) => void;
}

export const AuthContext = createContext<AuthContextType | null>(null);

function clearLegacyStorage(): void {
  try { sessionStorage.removeItem('nightflex:refresh-token'); } catch {  }
  try { localStorage.removeItem('refreshToken'); } catch {  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [sessionState, setSessionState] = useState<SessionState>(() =>
    hasPendingLogout() ? 'logout-pending' : hasSessionHint() ? 'restoring' : 'anonymous');
  const [sessionError, setSessionError] = useState<string | null>(null);
  const accessRef = useRef<string | null>(null);
  const sessionRef = useRef(0);
  const restoreRef = useRef(false);
  const busy = useRef(false);
  const [sessionBusy, setSessionBusy] = useState(false);

  const clearSession = useCallback(() => {
    sessionRef.current += 1;
    invalidateSessionRequests();
    accessRef.current = null;
    setAccessToken(null);
    setSessionState('anonymous');
    setSessionError(null);
    clearLegacyStorage();
  }, []);

  const handleAuth = useCallback((tokens: api.TokenResponse) => {
    sessionRef.current += 1;
    accessRef.current = tokens.access_token;
    setAccessToken(tokens.access_token);
    setSessionState('authenticated');
    setSessionError(null);
  }, []);

  const acceptSession = useCallback((tokens: api.TokenResponse) => {
    confirmAcceptedSession(tokens);
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    const result = await api.login({ identifier, password });
    if (api.isTwoFactorChallenge(result)) return result;
    acceptSession(result);
    return null;
  }, [acceptSession]);

  const logout = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setSessionBusy(true);
    clearSession();
    setSessionState('logout-pending');
    try {
      await api.logout();
      setSessionState('anonymous');
    } catch (error) {
      setSessionState('logout-pending');
      setSessionError(error instanceof Error ? error.message : 'Logout was not confirmed. Please retry.');
    } finally { busy.current = false; setSessionBusy(false); }
  }, [clearSession]);

  const retrySession = useCallback(async () => {
    if (busy.current) return;
    if (hasPendingLogout()) { await logout(); return; }
    if (accessRef.current) {
      setSessionState('authenticated');
      setSessionError(null);
      return;
    }
    if (!hasSessionHint()) { clearSession(); return; }
    busy.current = true;
    setSessionBusy(true);
    setSessionState('restoring');
    setSessionError(null);
    const generation = sessionRef.current;
    try { await api.refresh(); }
    catch (error) {
      if (generation !== sessionRef.current) return;
      if (error instanceof RefreshError && error.status === 401) clearSession();
      else {
        setSessionState('unavailable');
        setSessionError(error instanceof Error ? error.message : 'Unable to restore your session. Please retry.');
      }
    } finally { busy.current = false; setSessionBusy(false); }
  }, [clearSession, logout]);

  useEffect(() => {
    removeLegacyStreamWorker();
    setAuthClientHandlers({
      getTokens: () => ({ accessToken: accessRef.current }),
      onTokensRefreshed: handleAuth,
      onAuthenticationInvalid: clearSession,
      onSessionNotice: (message, pending) => {
        setSessionState(pending ? 'logout-pending' : message ? 'unavailable' : 'anonymous');
        setSessionError(message || null);
      },
    });
    if (restoreRef.current) return;
    restoreRef.current = true;
    clearLegacyStorage();
    void retrySession();
  }, [handleAuth, clearSession, retrySession]);

  return (
    <AuthContext.Provider value={{ accessToken, isAuthenticated: !!accessToken,
      isRestoring: sessionState === 'restoring', sessionState, sessionError, sessionBusy, retrySession,
      login, logout, clearSession, acceptSession }}>
      {children}
    </AuthContext.Provider>
  );
}
