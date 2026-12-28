"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shield } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SessionData, useAuth } from "@/lib/auth-context";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase/client";
import { Button, Card } from "@/components/ui";

export default function RegisterPage() {
  const { setSessionData } = useAuth();
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgName, setOrgName] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    setLoading(true);
    try {
      if (isSupabaseConfigured()) {
        const supabase = createSupabaseBrowserClient();
        const { data: supaData, error: supaErr } = await supabase.auth.signUp({
          email,
          password,
          options: { data: { full_name: fullName } },
        });
        if (!supaErr && supaData.session?.access_token) {
          const exchanged = await apiFetch<SessionData>("/api/auth/supabase-session", {
            method: "POST",
            body: JSON.stringify({
              supabase_access_token: supaData.session.access_token,
              full_name: fullName,
              organization_name: inviteToken ? undefined : orgName,
              invitation_token: inviteToken || undefined,
            }),
          });
          setSessionData(exchanged);
          router.push("/dashboard");
          return;
        }
        if (!supaErr && supaData.user && !supaData.session) {
          setNotice("Verification email sent via Supabase Auth. Please check your inbox and confirm your email before signing in.");
          setLoading(false);
          return;
        }
      }

      const data = await apiFetch<SessionData>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          organization_name: inviteToken ? undefined : orgName,
          invitation_token: inviteToken || undefined,
        }),
      });
      setSessionData(data);
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message || "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-pg-bg p-4">
      <Card className="w-full max-w-md p-6 sm:p-8">
        <div className="mb-6 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-pg-text">Create Organization Workspace</h1>
            <p className="text-xs text-pg-muted">Register as Organization Admin or accept an invite</p>
          </div>
        </div>
        {error && (
          <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
            {error}
          </div>
        )}
        {notice && (
          <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">
            {notice}
          </div>
        )}
        <form onSubmit={onSubmit} className="space-y-3.5">
          <div>
            <label className="mb-1 block text-xs font-medium text-pg-muted">Full Name</label>
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-pg-muted">Work Email</label>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-pg-muted">Password (min 8 chars)</label>
            <input type="password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-pg-muted">Organization Name (if creating new)</label>
            <input value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Acme Privacy Corp" className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-pg-muted">Invitation Token (optional)</label>
            <input value={inviteToken} onChange={(e) => setInviteToken(e.target.value)} placeholder="Paste invite token to join existing org" className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm font-mono" />
          </div>
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "Creating account..." : "Create Account"}
          </Button>
        </form>
        <div className="mt-4 text-center text-xs text-pg-muted">
          Already have an account? <Link href="/login" className="text-violet-400 hover:underline">Sign in</Link>
        </div>
      </Card>
    </div>
  );
}
