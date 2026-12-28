"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  PlugZap,
  Scale,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, LoadingState, PageHeader, StatCard } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function DashboardPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch("/api/dashboard/overview")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  return (
    <AppShell>
      <PageHeader
        title="Enterprise Privacy Overview"
        description="Real-time governance posture, discovered personal data, deletion orchestration, and security telemetry."
        badge={
          data && (
            <Badge variant={data.kpis.governance_status === "Healthy" ? "emerald" : "amber"}>
              <ShieldCheck className="h-3 w-3" />
              {data.kpis.governance_status} · Score {data.kpis.governance_score}/100
            </Badge>
          )
        }
      />

      {error && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">
          {error}
        </div>
      )}

      {!data ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <StatCard
              label="Discovered Data Assets"
              value={data.kpis.total_data_assets}
              subtext={`${data.kpis.personal_data_fields} personal data fields`}
              icon={<Database className="h-4 w-4 text-violet-400" />}
              tone="violet"
            />
            <StatCard
              label="Connected Systems"
              value={data.kpis.connected_systems}
              subtext={`${data.kpis.active_privacy_policies} active privacy policies`}
              icon={<PlugZap className="h-4 w-4 text-blue-400" />}
            />
            <StatCard
              label="Deletion Requests"
              value={`${data.kpis.pending_deletion_requests} pending`}
              subtext={`${data.kpis.completed_deletion_requests} completed`}
              icon={<Trash2 className="h-4 w-4 text-emerald-400" />}
            />
            <StatCard
              label="Open Privacy Risks"
              value={data.kpis.open_privacy_risks}
              subtext={`${data.kpis.data_retention_violations} retention violations`}
              icon={<AlertTriangle className="h-4 w-4 text-amber-400" />}
              tone={data.kpis.open_privacy_risks > 0 ? "amber" : "emerald"}
            />
            <StatCard
              label="Suspicious Access Events"
              value={data.kpis.suspicious_access_events}
              subtext={`${data.kpis.active_consents} active consent records`}
              icon={<Activity className="h-4 w-4 text-red-400" />}
              tone={data.kpis.suspicious_access_events > 0 ? "crimson" : "emerald"}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <h2 className="mb-3 text-sm font-semibold">Data Discovery Trend</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.charts.discovery_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1322", borderColor: "#1e293b", fontSize: 12 }} />
                    <Area type="monotone" dataKey="assets" stroke="#7c3aed" fill="#7c3aed" fillOpacity={0.2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <h2 className="mb-3 text-sm font-semibold">Privacy Sensitivity Distribution</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.charts.risk_distribution}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={48}
                      outerRadius={76}
                      paddingAngle={3}
                    >
                      {data.charts.risk_distribution.map((entry: any) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ backgroundColor: "#0d1322", borderColor: "#1e293b", fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex flex-wrap justify-center gap-3 text-xs text-pg-muted">
                {data.charts.risk_distribution.map((r: any) => (
                  <span key={r.name} className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: r.color }} />
                    {r.name}: {r.value}
                  </span>
                ))}
              </div>
            </Card>

            <Card>
              <h2 className="mb-3 text-sm font-semibold">Deletion Request Status</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.deletion_status}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="status" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1322", borderColor: "#1e293b", fontSize: 12 }} />
                    <Bar dataKey="count" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Security Events</h2>
                <Link href="/security" className="text-xs text-violet-400 hover:underline">
                  View all
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.recent_security_events.map((ev: any) => (
                  <div key={ev.id} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-pg-text">{ev.event_type}</span>
                      <Badge variant={ev.severity === "CRITICAL" || ev.severity === "HIGH" ? "crimson" : "amber"}>
                        {ev.severity}
                      </Badge>
                    </div>
                    <div className="mt-1 text-[11px] text-pg-muted">
                      {ev.actor_identity} → {ev.related_resource}
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Governance Activities</h2>
                <Link href="/audit" className="text-xs text-violet-400 hover:underline">
                  Audit explorer
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.recent_admin_activities.map((a: any) => (
                  <div key={a.id} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-[11px] font-medium text-pg-text">{a.action}</span>
                      <span className="text-[10px] text-pg-muted">#{a.sequence_number}</span>
                    </div>
                    <div className="mt-1 truncate text-[11px] text-pg-muted">
                      {a.actor_email} · {a.resource_reference}
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold">Connected System Health</h2>
                <Link href="/integrations" className="text-xs text-violet-400 hover:underline">
                  Manage
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.system_health.map((s: any) => (
                  <div key={s.id} className="flex items-center justify-between rounded-lg border border-pg-border bg-pg-panel p-2.5">
                    <div>
                      <div className="text-xs font-medium text-pg-text">{s.name}</div>
                      <div className="text-[11px] text-pg-muted">
                        {s.connector_type} {s.is_simulated ? "· Simulated" : ""}
                      </div>
                    </div>
                    <Badge variant={s.health_status === "HEALTHY" ? "emerald" : "amber"}>
                      {s.health_status === "HEALTHY" && <CheckCircle2 className="h-3 w-3" />}
                      {s.health_status}
                    </Badge>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
