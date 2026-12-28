"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Shield } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase/client";
import { Button, Card } from "@/components/ui";

export default function RecoverPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [stage, setStage] = useState<"request" | "confirm" | "done">("request");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function requestReset(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (isSupabaseConfigured() && !email.endsWith(".demo") && !email.endsWith(".net")) {
        const supabase = createSupabaseBrowserClient();
        const { error: supaErr } = await supabase.auth.resetPasswordForEmail(email);
        if (!supaErr) {
          setMessage("Password reset link dispatched via Supabase Auth.");
          return;
        }
      }
      const res = await apiFetch<any>("/api/auth/password-reset/request", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(res.message);
      if (res.demo_reset_token) {
        setToken(res.demo_reset_token);
      }
      setStage("confirm");
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function confirmReset(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      setStage("done");
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-pg-bg p-4">
      <Card className="w-full max-w-md p-6 sm:p-8">
        <div className="mb-5 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">Password Recovery</h1>
            <p className="text-xs text-pg-muted">Reset credentials securely</p>
          </div>
        </div>
        {error && <div className="mb-3 rounded-lg border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-400">{error}</div>}
        {message && <div className="mb-3 rounded-lg border border-violet-500/40 bg-violet-500/10 p-2.5 text-xs text-violet-300">{message}</div>}

        {stage === "request" && (
          <form onSubmit={requestReset} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs text-pg-muted">Account Email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
            </div>
            <Button type="submit" className="w-full">Request Recovery Token</Button>
          </form>
        )}

        {stage === "confirm" && (
          <form onSubmit={confirmReset} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs text-pg-muted">Recovery Token</label>
              <input required value={token} onChange={(e) => setToken(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 font-mono text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-pg-muted">New Password</label>
              <input type="password" minLength={8} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-sm" />
            </div>
            <Button type="submit" className="w-full">Update Password</Button>
          </form>
        )}

        {stage === "done" && (
          <div className="space-y-3 text-sm">
            <p className="text-emerald-400">Your password has been updated.</p>
            <Link href="/login" className="inline-block text-violet-400 hover:underline">Return to Sign In</Link>
          </div>
        )}

        <div className="mt-4 text-center text-xs text-pg-muted">
          <Link href="/login" className="hover:text-pg-text">Back to Login</Link>
        </div>
      </Card>
    </div>
  );
}
