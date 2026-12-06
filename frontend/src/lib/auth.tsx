import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, refreshSession, tokens } from "./api";
import type { Me } from "./types";

type AuthState = {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<Me>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
  can: (...perms: string[]) => boolean;
};

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const reload = useCallback(async () => {
    setUser(await api.get<Me>("/auth/me"));
  }, []);

  useEffect(() => {
    tokens.onLogout(() => {
      setUser(null);
      qc.clear();
    });
    (async () => {
      if (tokens.refresh() && (await refreshSession())) {
        try {
          await reload();
        } catch {
          tokens.clear();
        }
      }
      setLoading(false);
    })();
  }, [qc, reload]);

  const login = async (email: string, password: string) => {
    const t = await api.post<{ access_token: string; refresh_token: string }>("/auth/login", { email, password });
    tokens.set(t.access_token, t.refresh_token);
    const me = await api.get<Me>("/auth/me");
    setUser(me);
    return me;
  };

  const logout = async () => {
    const rt = tokens.refresh();
    try {
      if (rt) await api.post("/auth/logout", { refresh_token: rt });
    } catch {
      /* ignore */
    }
    tokens.clear();
    setUser(null);
    qc.clear();
  };

  const can = useCallback((...perms: string[]) => !!user && perms.every((p) => user.permissions.includes(p)), [user]);

  return <Ctx.Provider value={{ user, loading, login, logout, reload, can }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside provider");
  return c;
}
