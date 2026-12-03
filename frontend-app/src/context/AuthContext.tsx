import React, { createContext, useContext, useState } from "react";
import { api, UserSummary } from "../services/api";

interface AuthContextValue {
  user: UserSummary | null;
  accessToken: string | null;
  csrfToken: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<UserSummary>;
  logout: () => Promise<void>;
  setUser: React.Dispatch<React.SetStateAction<UserSummary | null>>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [csrfToken, setCsrfToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const login = async (email: string, password: string): Promise<UserSummary> => {
    setLoading(true);
    try {
      const resp = await api.login(email, password);
      setAccessToken(resp.access_token);
      setCsrfToken(resp.csrf_token);
      setUser(resp.user);
      return resp.user;
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {
    try {
      if (csrfToken) await api.logout(csrfToken);
    } catch {
      // Clear local session regardless of network errors
    } finally {
      setAccessToken(null);
      setCsrfToken(null);
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, accessToken, csrfToken, loading, login, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
