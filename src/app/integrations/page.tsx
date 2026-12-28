"use client";

import React, { useEffect, useState } from "react";
import { PlugZap, Plus, PowerOff, RefreshCw, Shield } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function IntegrationsPage() {
  const { hasPermission } = useAuth();
  const [sources, setSources] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [form, setForm] = useState({
    name: "",
    category: "Database",
    connector_type: "POSTGRESQL",
    host_or_endpoint: "",
    secret_credential: "",
    scan_authorized: true,
  });

  async function load() {
    setLoading(true);
    try {
      const data = await apiFetch<any[]>("/api/integrations");
      setSources(data);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function addIntegration(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/integrations", { method: "POST", body: JSON.stringify(form) });
    setForm({ name: "", category: "Database", connector_type: "POSTGRESQL", host_or_endpoint: "", secret_credential: "", scan_authorized: true });
    setMessage("Integration connected and credential encrypted at rest.");
    await load();
  }

  async function testSource(id: string) {
    const res = await apiFetch<any>(`/api/integrations/${id}/test`, { method: "POST" });
    setMessage(res.message);
    await load();
  }

  async function toggleAuth(id: string) {
    await apiFetch(`/api/integrations/${id}/toggle-auth`, { method: "POST" });
    await load();
  }

  async function disconnect(id: string) {
    await apiFetch(`/api/integrations/${id}/disconnect`, { method: "POST" });
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Third-Party Integrations"
        description="Manage database, cloud, and REST API connectors. Credentials are Fernet-encrypted on the backend and never exposed to client JavaScript."
      />

      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      {hasPermission("integrations:write") && (
        <Card className="mb-6">
          <h2 className="mb-3 text-sm font-semibold">Connect New Data Source</h2>
          <form onSubmit={addIntegration} className="grid gap-3 text-xs sm:grid-cols-5">
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="System name" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
            <select value={form.connector_type} onChange={(e) => setForm({ ...form, connector_type: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
              <option value="POSTGRESQL">PostgreSQL</option>
              <option value="SUPABASE">Supabase</option>
              <option value="REST_API">REST API</option>
              <option value="CSV">CSV Store</option>
            </select>
            <input required value={form.host_or_endpoint} onChange={(e) => setForm({ ...form, host_or_endpoint: e.target.value })} placeholder="Host / API Endpoint" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
            <input required type="password" value={form.secret_credential} onChange={(e) => setForm({ ...form, secret_credential: e.target.value })} placeholder="Secret / DSN (encrypted)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
            <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Add Connector</Button>
          </form>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {sources.map((s) => (
            <Card key={s.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-pg-border bg-pg-panel">
                    <PlugZap className="h-4 w-4 text-violet-400" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold">{s.name}</div>
                    <div className="font-mono text-[11px] text-pg-muted">{s.host_or_endpoint}</div>
                  </div>
                </div>
                <Badge variant={s.health_status === "HEALTHY" ? "emerald" : s.health_status === "DISCONNECTED" ? "crimson" : "amber"}>
                  {s.health_status}
                </Badge>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
                <Badge variant="blue">{s.connector_type}</Badge>
                <Badge variant={s.scan_authorized ? "emerald" : "amber"}>
                  {s.scan_authorized ? "Scan Authorized" : "Scan Locked"}
                </Badge>
                {s.is_simulated && <Badge variant="violet">Simulated Demo Adapter</Badge>}
                {s.credential_fingerprint && <Badge variant="neutral">Key SHA: {s.credential_fingerprint}</Badge>}
              </div>

              {s.last_error && (
                <div className="mt-2.5 rounded border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-300">
                  {s.last_error}
                </div>
              )}

              <div className="mt-4 flex flex-wrap gap-2">
                {hasPermission("integrations:test") && (
                  <Button size="sm" variant="secondary" onClick={() => testSource(s.id)}>
                    <RefreshCw className="h-3.5 w-3.5" /> Test Connection
                  </Button>
                )}
                {hasPermission("integrations:write") && (
                  <>
                    <Button size="sm" variant="secondary" onClick={() => toggleAuth(s.id)}>
                      <Shield className="h-3.5 w-3.5" /> {s.scan_authorized ? "Revoke Scan Auth" : "Authorize Scan"}
                    </Button>
                    {s.health_status !== "DISCONNECTED" && (
                      <Button size="sm" variant="danger" onClick={() => disconnect(s.id)}>
                        <PowerOff className="h-3.5 w-3.5" /> Disconnect
                      </Button>
                    )}
                  </>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
