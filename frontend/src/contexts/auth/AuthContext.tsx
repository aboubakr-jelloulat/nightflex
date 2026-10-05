import { createContext, useState, useCallback, useEffect, useRef, type ReactNode } from 'react';
import * as api from '../../modules/auth/api';
import { setAuthClientHandlers, setStreamAccessToken, RefreshError } from '../../lib/client';

interface AuthContextType {
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isRestoring: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (data: api.RegisterRequest) => Promise<void>;
  logout: () => Promise<void>;
  clearSession: () => void;
  acceptGoogleSession: (tokens: api.TokenResponse) => void;
}

export const AuthContext = createContext<AuthContextType | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

const refreshTokenKey = 'nightflex:refresh-token';

function isValidToken(value: string | null): value is string {
  return Boolean(value && value.length >= 16 && value.length <= 8_192 && /^[A-Za-z0-9._~-]+$/.test(value));
}

function getStoredRefreshToken(): string | null {
  try {
    const sessionToken = sessionStorage.getItem(refreshTokenKey);
    if (isValidToken(sessionToken)) return sessionToken;
    sessionStorage.removeItem(refreshTokenKey);

    // Migrate a previously persisted token once, then remove the durable copy.
    const legacyToken = localStorage.getItem('refreshToken');
    localStorage.removeItem('refreshToken');
    if (isValidToken(legacyToken)) {
      sessionStorage.setItem(refreshTokenKey, legacyToken);
      return legacyToken;
    }
  } catch {
    // Storage can be unavailable in private/locked-down browser contexts.
  }
  return null;
}

function storeRefreshToken(token: string): void {
  try { sessionStorage.setItem(refreshTokenKey, token); } catch { /* memory auth still works for this page */ }
}

function clearStoredRefreshToken(): void {
  try {
    sessionStorage.removeItem(refreshTokenKey);
    localStorage.removeItem('refreshToken');
  } catch { /* no persisted token to clear */ }
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState<string | null>(() =>
    getStoredRefreshToken()
  );
  const [isRestoring, setIsRestoring] = useState<boolean>(() =>
    !!getStoredRefreshToken()
  );
  const restoreRef = useRef(false);

  const isAuthenticated = !!accessToken;

  const handleAuth = useCallback((tokens: api.TokenResponse) => {
    if (!isValidToken(tokens.access_token) || !isValidToken(tokens.refresh_token)) {
      throw new Error('Invalid authentication response');
    }
    setAccessToken(tokens.access_token);
    setRefreshToken(tokens.refresh_token);
    storeRefreshToken(tokens.refresh_token);
    setAuthClientHandlers({
      getTokens: () => ({
        accessToken: tokens.access_token,
        refreshToken: tokens.refresh_token,
      }),
      onTokensRefreshed: handleAuth,
      onAuthenticationInvalid: () => {
        setAccessToken(null);
        setRefreshToken(null);
        clearStoredRefreshToken();
      },
    });
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const tokens = await api.login({ username, password });
    handleAuth(tokens);
  }, [handleAuth]);

  const register = useCallback(async (data: api.RegisterRequest) => {
    const tokens = await api.register(data);
    handleAuth(tokens);
  }, [handleAuth]);

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setRefreshToken(null);
    setIsRestoring(false);
    clearStoredRefreshToken();
    setStreamAccessToken(null);
    setAuthClientHandlers({ getTokens: () => ({ accessToken: null, refreshToken: null }),
      onTokensRefreshed: () => {}, onAuthenticationInvalid: () => {} });
  }, []);

  const logout = useCallback(async () => {
    try {
      if (refreshToken) {
        await api.logout(refreshToken);
      }
    } finally {
      setAccessToken(null);
      setRefreshToken(null);
      clearStoredRefreshToken();
    }
  }, [refreshToken]);

  useEffect(() => {
    if (restoreRef.current) {
      return;
    }
    restoreRef.current = true;

    const stored = getStoredRefreshToken();
    if (!stored) {
      setIsRestoring(false);
      return;
    }

    const refreshStored = async (): Promise<boolean> => {
      try {
        const tokens = await api.refresh({ refresh_token: stored });
        handleAuth(tokens);
        return true;
      } catch (err) {
        if (err instanceof RefreshError && err.status === 401) {
          setAccessToken(null);
          setRefreshToken(null);
          clearStoredRefreshToken();
          return false;
        }
        return false;
      }
    };

    (async () => {
      if (!(await refreshStored()) && getStoredRefreshToken()) {
        await refreshStored();
      }
      setIsRestoring(false);
    })();
  }, [handleAuth]);

  useEffect(() => {
    setStreamAccessToken(accessToken);
    setAuthClientHandlers({
      getTokens: () => ({ accessToken, refreshToken }),
      onTokensRefreshed: (tokens) => handleAuth(tokens),
      onAuthenticationInvalid: () => {
        setAccessToken(null);
        setRefreshToken(null);
        clearStoredRefreshToken();
      },
    });
  }, [accessToken, refreshToken, handleAuth]);

  return (
    <AuthContext.Provider
      value={{ accessToken, refreshToken, isAuthenticated, isRestoring, login, register, logout, clearSession, acceptGoogleSession: handleAuth }}
    >
      {children}
    </AuthContext.Provider>
  );
}
