"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase/client";

export interface OrgSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  role_slug: string;
}

export interface SessionData {
  access_token: string;
  demo_mode: boolean;
  supabase_configured: boolean;
  user: {
    id: string;
    email: string;
    full_name: string;
    email_verified: boolean;
    is_super_admin: boolean;
  };
  organization: {
    id: string;
    name: string;
    slug: string;
    industry: string;
    region: string;
    compliance_frameworks: string[];
    is_demo: boolean;
  };
  role: {
    id: string;
    name: string;
    slug: string;
  };
  permissions: string[];
  organizations: OrgSummary[];
}

interface AuthContextValue {
  session: SessionData | null;
  loading: boolean;
  theme: "dark" | "light";
  toggleTheme: () => void;
  setSessionData: (data: SessionData | null) => void;
  switchOrganization: (orgId: string) => Promise<void>;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<SessionData | null>(null);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  useEffect(() => {
    const savedTheme = (localStorage.getItem("pg_theme") as "dark" | "light") || "dark";
    setTheme(savedTheme);
    document.documentElement.classList.toggle("dark", savedTheme === "dark");
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      localStorage.setItem("pg_theme", next);
      document.documentElement.classList.toggle("dark", next === "dark");
      return next;
    });
  }, []);

  const setSessionData = useCallback((data: SessionData | null) => {
    if (data) {
      localStorage.setItem("pg_access_token", data.access_token);
      localStorage.setItem("pg_org_id", data.organization.id);
    } else {
      localStorage.removeItem("pg_access_token");
      localStorage.removeItem("pg_org_id");
    }
    setSession(data);
  }, []);

  const refreshSession = useCallback(async () => {
    const token = localStorage.getItem("pg_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<SessionData>("/api/auth/me");
      setSession(me);
    } catch {
      localStorage.removeItem("pg_access_token");
      localStorage.removeItem("pg_org_id");
      setSession(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const switchOrganization = useCallback(
    async (orgId: string) => {
      localStorage.setItem("pg_org_id", orgId);
      const me = await apiFetch<SessionData>("/api/auth/me");
      setSessionData(me);
    },
    [setSessionData]
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore if token already expired
    }
    if (isSupabaseConfigured()) {
      try {
        const supabase = createSupabaseBrowserClient();
        await supabase.auth.signOut();
      } catch {
        // Ignore if no Supabase browser session
      }
    }
    setSessionData(null);
  }, [setSessionData]);

  const hasPermission = useCallback(
    (perm: string) => {
      if (!session) return false;
      if (session.user.is_super_admin) return true;
      return session.permissions.includes(perm);
    },
    [session]
  );

  return (
    <AuthContext.Provider
      value={{
        session,
        loading,
        theme,
        toggleTheme,
        setSessionData,
        switchOrganization,
        refreshSession,
        logout,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
