"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode
} from "react";
import { ApiError, fetchCurrentUser, loginUser, registerUser } from "@/lib/api";
import {
  AUTH_CHANGED_EVENT,
  clearAuthSession,
  getAuthToken,
  getStoredAuthUser,
  setAuthSession
} from "@/lib/storage";
import type { AuthUser } from "@/lib/types";

type AuthContextValue = {
  user: AuthUser | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const syncFromStorage = useCallback(async () => {
    const storedToken = getAuthToken();
    const storedUser = getStoredAuthUser();

    if (!storedToken) {
      setToken(null);
      setUser(null);
      setLoading(false);
      return;
    }

    setToken(storedToken);
    if (storedUser) {
      setUser(storedUser);
    }

    try {
      const verified = await fetchCurrentUser();
      setUser(verified);
      setAuthSession(storedToken, verified);
    } catch (err) {
      // Only clear stored session when the backend explicitly rejects the token (401/403).
      // Preserve session if Render Free is cold-starting or temporarily unreachable.
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        clearAuthSession();
        setToken(null);
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void syncFromStorage();

    const handleAuthChanged = () => {
      const currentToken = getAuthToken();
      const currentUser = getStoredAuthUser();
      setToken(currentToken);
      setUser(currentUser);
    };

    window.addEventListener(AUTH_CHANGED_EVENT, handleAuthChanged);
    window.addEventListener("storage", handleAuthChanged);

    return () => {
      window.removeEventListener(AUTH_CHANGED_EVENT, handleAuthChanged);
      window.removeEventListener("storage", handleAuthChanged);
    };
  }, [syncFromStorage]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await loginUser({ email, password });
    setAuthSession(response.access_token, response.user);
    setToken(response.access_token);
    setUser(response.user);
  }, []);

  const register = useCallback(async (email: string, password: string, fullName: string) => {
    const response = await registerUser({ email, password, full_name: fullName });
    setAuthSession(response.access_token, response.user);
    setToken(response.access_token);
    setUser(response.user);
  }, []);

  const logout = useCallback(() => {
    clearAuthSession();
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      token,
      loading,
      login,
      register,
      logout
    }),
    [user, token, loading, login, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return context;
}
