"use client";

import React from "react";
import { Loader2 } from "lucide-react";

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-xl border border-pg-border bg-pg-surface p-5 shadow-sm ${className}`}
    >
      {children}
    </div>
  );
}

export function Badge({
  children,
  variant = "neutral",
}: {
  children: React.ReactNode;
  variant?: "neutral" | "violet" | "blue" | "emerald" | "amber" | "crimson";
}) {
  const styles: Record<string, string> = {
    neutral: "border-pg-border bg-pg-panel text-pg-muted",
    violet: "border-violet-500/30 bg-violet-500/10 text-violet-400",
    blue: "border-blue-500/30 bg-blue-500/10 text-blue-400",
    emerald: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    amber: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    crimson: "border-red-500/30 bg-red-500/10 text-red-400",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[variant]}`}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
}) {
  const variants: Record<string, string> = {
    primary:
      "bg-gradient-to-r from-violet-600 to-blue-600 text-white hover:from-violet-500 hover:to-blue-500 border border-violet-500/40",
    secondary:
      "bg-pg-panel text-pg-text hover:bg-pg-elevated border border-pg-border",
    danger:
      "bg-red-600/15 text-red-400 hover:bg-red-600/25 border border-red-500/30",
    ghost: "bg-transparent text-pg-muted hover:text-pg-text hover:bg-pg-panel",
  };
  const sizes: Record<string, string> = {
    sm: "px-3 py-1.5 text-xs",
    md: "px-4 py-2 text-sm",
  };
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${sizes[size]} ${className}`}
    >
      {children}
    </button>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  badge,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
  badge?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 border-b border-pg-border pb-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="flex items-center gap-2.5">
          <h1 className="text-xl font-semibold tracking-tight text-pg-text">{title}</h1>
          {badge}
        </div>
        <p className="mt-1 text-sm text-pg-muted">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  subtext,
  icon,
  tone = "default",
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon?: React.ReactNode;
  tone?: "default" | "emerald" | "amber" | "crimson" | "violet";
}) {
  const toneBorder: Record<string, string> = {
    default: "border-pg-border",
    emerald: "border-emerald-500/30",
    amber: "border-amber-500/30",
    crimson: "border-red-500/30",
    violet: "border-violet-500/30",
  };
  return (
    <div className={`rounded-xl border bg-pg-surface p-4 ${toneBorder[tone]}`}>
      <div className="flex items-center justify-between text-xs font-medium text-pg-muted">
        <span>{label}</span>
        {icon}
      </div>
      <div className="mt-2 text-2xl font-semibold tracking-tight text-pg-text">{value}</div>
      {subtext && <div className="mt-1 text-xs text-pg-muted">{subtext}</div>}
    </div>
  );
}

export function LoadingState({ label = "Loading governance data..." }: { label?: string }) {
  return (
    <div className="flex min-h-[240px] flex-col items-center justify-center gap-3 text-sm text-pg-muted">
      <Loader2 className="h-5 w-5 animate-spin text-violet-500" />
      <span>{label}</span>
    </div>
  );
}
