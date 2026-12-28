"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Bell,
  Building2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Code2,
  Database,
  FileBarChart,
  GitBranch,
  KeyRound,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Moon,
  PlugZap,
  Scale,
  Search,
  Shield,
  ShieldAlert,
  Sun,
  Trash2,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api";

interface NavItem {
  href: string;
  label: string;
  icon: React.ReactNode;
  perm?: string;
  section: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" />, perm: "dashboard:read", section: "Overview" },
  { href: "/discovery", label: "Data Discovery", icon: <Search className="h-4 w-4" />, perm: "discovery:read", section: "Data & Mapping" },
  { href: "/inventory", label: "Data Inventory", icon: <Database className="h-4 w-4" />, perm: "inventory:read", section: "Data & Mapping" },
  { href: "/lineage", label: "Data Lineage", icon: <GitBranch className="h-4 w-4" />, perm: "lineage:read", section: "Data & Mapping" },
  { href: "/consents", label: "Consent Manager", icon: <UserCheck className="h-4 w-4" />, perm: "consent:read", section: "Governance" },
  { href: "/governance", label: "Access Governance", icon: <KeyRound className="h-4 w-4" />, perm: "governance:read", section: "Governance" },
  { href: "/policies", label: "Policy Engine", icon: <Scale className="h-4 w-4" />, perm: "policies:read", section: "Governance" },
  { href: "/retention", label: "Retention Rules", icon: <Clock className="h-4 w-4" />, perm: "retention:read", section: "Operations" },
  { href: "/deletions", label: "Deletion Orchestrator", icon: <Trash2 className="h-4 w-4" />, perm: "deletion:read", section: "Operations" },
  { href: "/privacy-requests", label: "Privacy Requests", icon: <CheckCircle2 className="h-4 w-4" />, perm: "deletion:read", section: "Operations" },
  { href: "/security", label: "Security Monitoring", icon: <ShieldAlert className="h-4 w-4" />, perm: "security:read", section: "Security & Audit" },
  { href: "/audit", label: "Audit Explorer", icon: <Activity className="h-4 w-4" />, perm: "audit:read", section: "Security & Audit" },
  { href: "/reports", label: "Compliance Reports", icon: <FileBarChart className="h-4 w-4" />, perm: "reports:read", section: "Security & Audit" },
  { href: "/integrations", label: "Integrations", icon: <PlugZap className="h-4 w-4" />, perm: "integrations:read", section: "Platform" },
  { href: "/developer", label: "Developer Portal", icon: <Code2 className="h-4 w-4" />, perm: "developer:read", section: "Platform" },
  { href: "/portal", label: "Individual Portal", icon: <Lock className="h-4 w-4" />, perm: "portal:use", section: "Customer" },
  { href: "/users", label: "Users & Roles", icon: <Users className="h-4 w-4" />, perm: "governance:read", section: "Administration" },
  { href: "/settings", label: "Org Settings", icon: <Building2 className="h-4 w-4" />, perm: "org:read", section: "Administration" },
  { href: "/notifications", label: "Notifications", icon: <Bell className="h-4 w-4" />, perm: "notifications:read", section: "Administration" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { session, loading, theme, toggleTheme, switchOrganization, logout, hasPermission } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    if (!loading && !session) {
      router.replace("/login");
    }
  }, [loading, session, router]);

  useEffect(() => {
    if (!session) return;
    apiFetch<any[]>("/api/notifications")
      .then((items) => setUnreadCount(items.filter((n) => !n.is_read).length))
      .catch(() => setUnreadCount(0));
  }, [session, pathname]);

  if (loading || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-pg-bg text-sm text-pg-muted">
        Verifying PrivacyGuard session...
      </div>
    );
  }

  const visibleItems = NAV_ITEMS.filter((item) => !item.perm || hasPermission(item.perm));
  const sections = Array.from(new Set(visibleItems.map((i) => i.section)));

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center justify-between border-b border-pg-border px-3">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white shadow-sm">
            <Shield className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="leading-tight">
              <div className="text-sm font-semibold tracking-tight text-pg-text">PrivacyGuard</div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-violet-400">
                Enterprise
              </div>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="hidden rounded-md p-1 text-pg-muted hover:bg-pg-panel hover:text-pg-text lg:inline-flex"
          title="Toggle sidebar"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-2.5 py-4">
        {sections.map((section) => (
          <div key={section}>
            {!collapsed && (
              <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-pg-muted">
                {section}
              </div>
            )}
            <div className="space-y-0.5">
              {visibleItems
                .filter((i) => i.section === section)
                .map((item) => {
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      title={collapsed ? item.label : undefined}
                      className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                        active
                          ? "bg-gradient-to-r from-violet-600/20 to-blue-600/15 text-violet-300 border border-violet-500/30"
                          : "text-pg-muted hover:bg-pg-panel hover:text-pg-text border border-transparent"
                      }`}
                    >
                      <span className={active ? "text-violet-400" : ""}>{item.icon}</span>
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </Link>
                  );
                })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-pg-border p-3">
        {!collapsed && (
          <div className="mb-2 rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
            <div className="truncate text-xs font-medium text-pg-text">{session.user.full_name}</div>
            <div className="truncate text-[11px] text-pg-muted">{session.role.name}</div>
          </div>
        )}
        <button
          onClick={async () => {
            await logout();
            router.push("/login");
          }}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5 text-xs font-medium text-pg-muted hover:text-red-400"
        >
          <LogOut className="h-3.5 w-3.5" />
          {!collapsed && <span>Sign out</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-pg-bg text-pg-text">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-pg-border bg-pg-surface transition-all lg:block ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64 border-r border-pg-border bg-pg-surface">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-md p-1 text-pg-muted hover:text-pg-text"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-pg-border bg-pg-surface/90 px-4 backdrop-blur-md">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-pg-border p-1.5 text-pg-muted lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-violet-400" />
              <select
                value={session.organization.id}
                onChange={(e) => switchOrganization(e.target.value)}
                className="rounded-md border border-pg-border bg-pg-panel px-2.5 py-1 text-xs font-medium text-pg-text focus:outline-none"
              >
                {session.organizations.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({o.role})
                  </option>
                ))}
              </select>
              {session.organization.is_demo && (
                <span className="hidden rounded-full border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 text-[10px] font-medium text-violet-400 sm:inline-block">
                  DEMO ENVIRONMENT
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/docs"
              className="hidden rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1 text-xs font-medium text-pg-muted hover:text-pg-text sm:inline-block"
            >
              Docs
            </Link>
            <button
              onClick={toggleTheme}
              className="rounded-lg border border-pg-border bg-pg-panel p-1.5 text-pg-muted hover:text-pg-text"
              title="Toggle light/dark mode"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link
              href="/notifications"
              className="relative rounded-lg border border-pg-border bg-pg-panel p-1.5 text-pg-muted hover:text-pg-text"
              title="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-violet-600 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
