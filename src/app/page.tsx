"use client";

import React from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Code2,
  Database,
  GitBranch,
  Lock,
  Moon,
  Scale,
  Shield,
  ShieldCheck,
  Sun,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";

export default function LandingPage() {
  const { theme, toggleTheme, session } = useAuth();

  return (
    <div className="min-h-screen bg-pg-bg text-pg-text">
      <header className="sticky top-0 z-30 border-b border-pg-border bg-pg-surface/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
              <Shield className="h-4 w-4" />
            </div>
            <span className="text-base font-semibold tracking-tight">PrivacyGuard</span>
          </div>
          <nav className="flex items-center gap-3 text-sm">
            <Link href="/docs" className="text-pg-muted hover:text-pg-text">
              Documentation
            </Link>
            <button
              onClick={toggleTheme}
              className="rounded-lg border border-pg-border bg-pg-panel p-2 text-pg-muted hover:text-pg-text"
              title="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            {session ? (
              <Link
                href={session.role.slug === "individual" ? "/portal" : "/dashboard"}
                className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-medium text-white"
              >
                Open Workspace <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="rounded-lg border border-pg-border bg-pg-panel px-3.5 py-2 text-xs font-medium hover:bg-pg-elevated"
                >
                  Sign In
                </Link>
                <Link
                  href="/register"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-medium text-white"
                >
                  Get Started <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="mx-auto max-w-3xl text-center">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-violet-500/30 bg-violet-500/10 px-3 py-1 text-xs font-medium text-violet-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            Enterprise Privacy Governance · DPDP & GDPR Ready Workflows
          </div>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-5xl">
            Know Your Data. Control Your Privacy. Prove Your Compliance.
          </h1>
          <p className="mt-4 text-base text-pg-muted sm:text-lg">
            Unified personal data discovery, declarative policy enforcement, idempotent deletion orchestration,
            anomaly detection, and hash-chained audit evidence built for modern engineering and security teams.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/login"
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-5 py-2.5 text-sm font-medium text-white shadow-sm hover:from-violet-500 hover:to-blue-500"
            >
              Launch ShopSphere Demo <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/docs"
              className="inline-flex items-center gap-2 rounded-lg border border-pg-border bg-pg-surface px-5 py-2.5 text-sm font-medium hover:bg-pg-panel"
            >
              Explore API & Architecture
            </Link>
          </div>
        </div>

        <section className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: <Database className="h-5 w-5 text-violet-400" />,
              title: "Personal Data Discovery",
              desc: "Authorized connector scanning across PostgreSQL, Supabase, CSV, JSON, and REST APIs using regex rules and Presidio classification with masked samples.",
            },
            {
              icon: <Scale className="h-5 w-5 text-blue-400" />,
              title: "Developer-First Policy Engine",
              desc: "Versioned, structured privacy rules evaluated in real time via REST API v1 and interactive playground with explainable ALLOW / DENY / REQUIRE_REVIEW decisions.",
            },
            {
              icon: <Trash2 className="h-5 w-5 text-emerald-400" />,
              title: "12-Step Deletion Orchestrator",
              desc: "Identity verification, legal-hold checks, idempotent connector tasks, retry handling, manual review escalations, and verifiable evidence packages.",
            },
            {
              icon: <GitBranch className="h-5 w-5 text-cyan-400" />,
              title: "Interactive Data Lineage",
              desc: "Map how personal fields move across websites, APIs, databases, and analytics pipelines with explicit distinction between declared and observed flows.",
            },
            {
              icon: <Activity className="h-5 w-5 text-amber-400" />,
              title: "Anomaly & Audit Ledger",
              desc: "Scikit-learn IsolationForest + rule-based suspicious access detection paired with a sequential SHA-256 hash-chained audit trail.",
            },
            {
              icon: <Code2 className="h-5 w-5 text-violet-400" />,
              title: "Multi-Tenant RBAC & Portal",
              desc: "Strict organization isolation across 7 enterprise roles plus a dedicated authenticated Individual Privacy Portal for consent and DSAR self-service.",
            },
          ].map((f) => (
            <div key={f.title} className="rounded-xl border border-pg-border bg-pg-surface p-5">
              <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg border border-pg-border bg-pg-panel">
                {f.icon}
              </div>
              <h3 className="text-sm font-semibold">{f.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-pg-muted">{f.desc}</p>
            </div>
          ))}
        </section>

        <section className="mt-12 rounded-xl border border-pg-border bg-pg-surface p-6">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <div className="flex items-center gap-2 text-xs font-medium text-violet-400">
                <Lock className="h-3.5 w-3.5" /> Demo Mode & Transparency
              </div>
              <h2 className="mt-1 text-base font-semibold">ShopSphere Enterprise Sandbox Ready</h2>
              <p className="mt-1 text-xs text-pg-muted">
                All seed data uses synthetic personas and masked identifiers. Simulated connector actions are clearly labeled
                and never represented as verified operations on external production infrastructure.
              </p>
            </div>
            <Link
              href="/login"
              className="shrink-0 rounded-lg border border-violet-500/40 bg-violet-500/10 px-4 py-2 text-xs font-medium text-violet-300 hover:bg-violet-500/20"
            >
              Sign in as any Role
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}
