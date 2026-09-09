import { createContext, useState, useCallback, useEffect, useRef, type ReactNode } from 'react';
import * as api from '../../modules/auth/api';
import { setAuthClientHandlers, RefreshError } from '../../lib/client';

interface AuthContextType {
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isRestoring: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (data: api.RegisterRequest) => Promise<void>;
  logout: () => Promise<void>;
  error: string | null;
  clearError: () => void;
}

export const AuthContext = createContext<AuthContextType | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState<string | null>(() =>
    localStorage.getItem('refreshToken')
  );
  const [error, setError] = useState<string | null>(null);
  const [isRestoring, setIsRestoring] = useState<boolean>(() =>
    !!localStorage.getItem('refreshToken')
  );
  const restoreRef = useRef(false);

  const isAuthenticated = !!accessToken;

  const clearError = useCallback(() => setError(null), []);

  const handleAuth = useCallback((tokens: api.TokenResponse) => {
    setAccessToken(tokens.access_token);
    setRefreshToken(tokens.refresh_token);
    localStorage.setItem('refreshToken', tokens.refresh_token);
    setError(null);
    setAuthClientHandlers({
      getTokens: () => ({
        accessToken: tokens.access_token,
        refreshToken: tokens.refresh_token,
      }),
      onTokensRefreshed: handleAuth,
    });
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    try {
      const tokens = await api.login({ username, password });
      handleAuth(tokens);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
      throw err;
    }
  }, [handleAuth]);

  const register = useCallback(async (data: api.RegisterRequest) => {
    try {
      const tokens = await api.register(data);
      handleAuth(tokens);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
      throw err;
    }
  }, [handleAuth]);

  const logout = useCallback(async () => {
    try {
      if (refreshToken) {
        await api.logout(refreshToken);
      }
    } finally {
      setAccessToken(null);
      setRefreshToken(null);
      localStorage.removeItem('refreshToken');
      setError(null);
    }
  }, [refreshToken]);

  useEffect(() => {
    if (restoreRef.current) {
      return;
    }
    restoreRef.current = true;

    const stored = localStorage.getItem('refreshToken');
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
          localStorage.removeItem('refreshToken');
          return false;
        }
        return false;
      }
    };

    (async () => {
      if (!(await refreshStored()) && localStorage.getItem('refreshToken')) {
        await refreshStored();
      }
      setIsRestoring(false);
    })();
  }, [handleAuth]);

  useEffect(() => {
    setAuthClientHandlers({
      getTokens: () => ({ accessToken, refreshToken }),
      onTokensRefreshed: (tokens) => handleAuth(tokens),
    });
  }, [accessToken, refreshToken, handleAuth]);

  return (
    <AuthContext.Provider
      value={{ accessToken, refreshToken, isAuthenticated, isRestoring, login, register, logout, error, clearError }}
    >
      {children}
    </AuthContext.Provider>
  );
}
