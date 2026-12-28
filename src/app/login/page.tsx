"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, KeyRound, Shield } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SessionData, useAuth } from "@/lib/auth-context";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase/client";
import { Button, Card } from "@/components/ui";

const DEMO_ACCOUNTS = [
  { label: "Organization Admin", email: "admin@shopsphere.demo", org: "ShopSphere", desc: "Full org control" },
  { label: "Privacy Officer (DPO)", email: "dpo@shopsphere.demo", org: "ShopSphere", desc: "Approvals, retention, deletions" },
  { label: "Security Analyst", email: "soc@shopsphere.demo", org: "ShopSphere", desc: "Anomalies & incident triage" },
  { label: "Developer", email: "dev@shopsphere.demo", org: "ShopSphere", desc: "Policy engine & API v1 keys" },
  { label: "Auditor", email: "auditor@shopsphere.demo", org: "ShopSphere", desc: "Read-only audit & evidence" },
  { label: "Super Administrator", email: "superadmin@privacyguard.io", org: "Platform", desc: "Cross-org governance" },
  { label: "Individual / Customer", email: "aarav.mehta@example.net", org: "ShopSphere", desc: "Self-service privacy portal" },
  { label: "FinLedger Tenant Admin", email: "admin@finledger.demo", org: "FinLedger Corp", desc: "Verify strict tenant isolation" },
];

export default function LoginPage() {
  const { setSessionData } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("dpo@shopsphere.demo");
  const [password, setPassword] = useState("PrivacyGuard!2026");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const supabaseEnabled = isSupabaseConfigured();

  async function handleLogin(targetEmail = email, targetPassword = password, useSupabase = true) {
    setError("");
    setLoading(true);
    try {
      if (useSupabase && supabaseEnabled && !targetEmail.endsWith(".demo") && targetEmail !== "superadmin@privacyguard.io" && targetEmail !== "aarav.mehta@example.net") {
        const supabase = createSupabaseBrowserClient();
        const { data: supaData, error: supaErr } = await supabase.auth.signInWithPassword({
          email: targetEmail,
          password: targetPassword,
        });
        if (!supaErr && supaData.session?.access_token) {
          const exchanged = await apiFetch<SessionData>("/api/auth/supabase-session", {
            method: "POST",
            body: JSON.stringify({ supabase_access_token: supaData.session.access_token }),
          });
          setSessionData(exchanged);
          router.push(exchanged.role.slug === "individual" ? "/portal" : "/dashboard");
          return;
        }
      }

      const data = await apiFetch<SessionData>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: targetEmail, password: targetPassword }),
      });
      setSessionData(data);
      router.push(data.role.slug === "individual" ? "/portal" : "/dashboard");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-pg-bg p-4">
      <div className="grid w-full max-w-5xl gap-6 lg:grid-cols-2">
        <Card className="p-6 sm:p-8">
          <div className="mb-6 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
                <Shield className="h-4 w-4" />
              </div>
              <div>
                <h1 className="text-lg font-semibold text-pg-text">Sign in to PrivacyGuard</h1>
                <p className="text-xs text-pg-muted">Enterprise Privacy Governance Platform</p>
              </div>
            </div>
            {supabaseEnabled && (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-medium text-emerald-400">
                <CheckCircle2 className="h-3 w-3" /> Supabase Auth
              </span>
            )}
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleLogin();
            }}
            className="space-y-4"
          >
            <div>
              <label className="mb-1.5 block text-xs font-medium text-pg-muted">Work Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm text-pg-text focus:border-violet-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-pg-muted">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm text-pg-text focus:border-violet-500 focus:outline-none"
              />
            </div>
            <Button type="submit" disabled={loading} className="w-full">
              {loading ? "Signing in..." : "Sign In"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          <div className="mt-5 flex items-center justify-between text-xs text-pg-muted">
            <Link href="/recover" className="hover:text-violet-400">
              Forgot password?
            </Link>
            <Link href="/register" className="hover:text-violet-400">
              Create organization account
            </Link>
          </div>
          <div className="mt-4 border-t border-pg-border pt-4 text-[11px] text-pg-muted">
            Demo password for all seeded accounts: <code className="font-mono text-pg-text">PrivacyGuard!2026</code>
          </div>
        </Card>

        <Card className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-pg-text">Demo Role Quick-Sign-In</h2>
              <p className="text-xs text-pg-muted">
                Test backend RBAC permissions and multi-tenant isolation across ShopSphere & FinLedger.
              </p>
            </div>
            <KeyRound className="h-4 w-4 text-violet-400" />
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                disabled={loading}
                onClick={() => {
                  setEmail(acc.email);
                  setPassword("PrivacyGuard!2026");
                  handleLogin(acc.email, "PrivacyGuard!2026");
                }}
                className="rounded-lg border border-pg-border bg-pg-panel p-3 text-left transition hover:border-violet-500/50 hover:bg-pg-elevated"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-pg-text">{acc.label}</span>
                  <span className="rounded bg-violet-500/10 px-1.5 py-0.5 text-[10px] text-violet-400">
                    {acc.org}
                  </span>
                </div>
                <div className="mt-1 truncate font-mono text-[11px] text-pg-muted">{acc.email}</div>
                <div className="mt-1 text-[11px] text-pg-muted">{acc.desc}</div>
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
