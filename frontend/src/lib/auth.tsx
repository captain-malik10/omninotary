import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, refreshAccess, setSessionExpiredHandler, toApiError, tokens } from "./api";

export type Role = "platform_admin" | "firm_admin" | "notary" | "lawyer" | "assistant" | "client";

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  role: Role;
  role_name: string;
  tenant: { id: number; name: string; slug: string; plan: string; jurisdiction_settings: Record<string, unknown> } | null;
  office: { id: number; name: string } | null;
}

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  acceptTokens: (data: { access: string; refresh: string; user: User }) => void;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export const ROLE_HOME: Record<Role, string> = {
  platform_admin: "/platform/tenants",
  firm_admin: "/dashboard",
  notary: "/notary",
  lawyer: "/lawyer",
  assistant: "/calendar",
  client: "/portal",
};

export const STAFF: Role[] = ["firm_admin", "notary", "lawyer", "assistant"];

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const reload = useCallback(async () => {
    const r = await api.get<User>("/auth/me");
    setUser(r.data);
  }, []);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      tokens.clear();
      setUser(null);
    });
    (async () => {
      try {
        // A still-valid access token (sessionStorage) avoids a refresh — and therefore a rotation — on every reload.
        if (tokens.validAccess() || (await refreshAccess())) await reload();
      } catch {
        tokens.clear();
      } finally {
        setLoading(false);
      }
    })();
  }, [reload]);

  const acceptTokens = useCallback((data: { access: string; refresh: string; user: User }) => {
    tokens.setAccess(data.access);
    tokens.setRefresh(data.refresh);
    setUser(data.user);
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      try {
        const r = await api.post("/auth/login", { email, password });
        acceptTokens(r.data);
        return r.data.user as User;
      } catch (e) {
        throw toApiError(e);
      }
    },
    [acceptTokens],
  );

  const logout = useCallback(async () => {
    const refresh = tokens.refresh;
    try {
      if (refresh) await api.post("/auth/logout", { refresh });
    } catch {
      /* already invalid */
    }
    tokens.clear();
    setUser(null);
    qc.clear();
  }, [qc]);

  const value = useMemo(() => ({ user, loading, login, acceptTokens, logout, reload }), [
    user, loading, login, acceptTokens, logout, reload,
  ]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export function hasRole(user: User | null, ...roles: Role[]) {
  return !!user && (roles.includes(user.role) || user.role === "platform_admin");
}
