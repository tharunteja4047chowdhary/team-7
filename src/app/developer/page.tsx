"use client";

import React, { useEffect, useState } from "react";
import { Code2, ExternalLink, Key, Play, Plus, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

const ALL_SCOPES = [
  "policies:evaluate",
  "assets:read",
  "consents:read",
  "consents:write",
  "requests:read",
  "requests:write",
  "audit:read",
  "integrations:test",
];

export default function DeveloperPortalPage() {
  const { hasPermission } = useAuth();
  const [keys, setKeys] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [newKeyName, setNewKeyName] = useState("Checkout Service API Key");
  const [selectedScopes, setSelectedScopes] = useState<string[]>(["policies:evaluate", "assets:read", "consents:read"]);
  const [createdSecret, setCreatedSecret] = useState("");

  // Live API v1 testing playground
  const [apiKeyInput, setApiKeyInput] = useState("pg_live_shopsphere_demo_key_9f8e7d6c5b4a3210");
  const [endpoint, setEndpoint] = useState("POST /api/v1/policies/evaluate");
  const [bodyJson, setBodyJson] = useState(
    JSON.stringify({ context: { data_category: "Email", processing_purpose: "Marketing", consent_status: "WITHDRAWN", email: "user@example.org" } }, null, 2)
  );
  const [playgroundResp, setPlaygroundResp] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [k, l] = await Promise.all([
        apiFetch<any[]>("/api/developer/keys"),
        apiFetch<any[]>("/api/developer/logs"),
      ]);
      setKeys(k);
      setLogs(l);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function createKey(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<any>("/api/developer/keys", {
      method: "POST",
      body: JSON.stringify({ name: newKeyName, scopes: selectedScopes }),
    });
    setCreatedSecret(res.api_key);
    setApiKeyInput(res.api_key);
    await load();
  }

  async function revokeKey(id: string) {
    await apiFetch(`/api/developer/keys/${id}/revoke`, { method: "POST" });
    await load();
  }

  async function executePlayground() {
    const [method, path] = endpoint.split(" ");
    try {
      const res = await fetch(`/backend-api${path}`, {
        method,
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": apiKeyInput,
        },
        body: method === "POST" ? bodyJson : undefined,
      });
      const text = await res.text();
      setPlaygroundResp(`HTTP ${res.status}\n${text}`);
      await load();
    } catch (e: any) {
      setPlaygroundResp(`Error: ${e.message}`);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Developer-First Privacy API Portal"
        description="Manage scoped API keys, inspect redacted request/response logs, and test PrivacyGuard v1 endpoints interactively."
        actions={
          <a
            href="/backend-api/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-pg-border bg-pg-panel px-3 py-1.5 text-xs font-medium hover:bg-pg-elevated"
          >
            OpenAPI Swagger <ExternalLink className="h-3.5 w-3.5" />
          </a>
        }
      />

      {createdSecret && (
        <Card className="mb-4 border-emerald-500/40 bg-emerald-500/5">
          <div className="text-xs font-semibold text-emerald-400">New Scoped API Key Created (Copy now — shown once)</div>
          <code className="mt-1 block font-mono text-xs text-pg-text">{createdSecret}</code>
        </Card>
      )}

      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center gap-2">
            <Code2 className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold">API v1 Interactive Playground</h2>
          </div>
          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-pg-muted">X-API-Key</label>
              <input value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
            </div>
            <div>
              <label className="mb-1 block text-pg-muted">Endpoint</label>
              <select value={endpoint} onChange={(e) => setEndpoint(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono">
                <option value="POST /api/v1/policies/evaluate">POST /api/v1/policies/evaluate</option>
                <option value="GET /api/v1/data-assets">GET /api/v1/data-assets</option>
                <option value="GET /api/v1/consents">GET /api/v1/consents</option>
                <option value="GET /api/v1/audit-events">GET /api/v1/audit-events</option>
              </select>
            </div>
            {endpoint.startsWith("POST") && (
              <textarea rows={4} value={bodyJson} onChange={(e) => setBodyJson(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel p-2.5 font-mono" />
            )}
            <Button size="sm" onClick={executePlayground}><Play className="h-3.5 w-3.5" /> Send API Request</Button>
            {playgroundResp && (
              <pre className="max-h-48 overflow-auto rounded-lg border border-pg-border bg-pg-bg p-3 font-mono text-[11px] text-emerald-300">
                {playgroundResp}
              </pre>
            )}
          </div>
        </Card>

        {hasPermission("developer:write") && (
          <Card>
            <div className="mb-3 flex items-center gap-2">
              <Key className="h-4 w-4 text-blue-400" />
              <h2 className="text-sm font-semibold">Create Scoped API Key</h2>
            </div>
            <form onSubmit={createKey} className="space-y-3 text-xs">
              <input required value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)} placeholder="Key label" className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2" />
              <div className="flex flex-wrap gap-2">
                {ALL_SCOPES.map((s) => {
                  const checked = selectedScopes.includes(s);
                  return (
                    <button
                      type="button"
                      key={s}
                      onClick={() => setSelectedScopes(checked ? selectedScopes.filter((x) => x !== s) : [...selectedScopes, s])}
                      className={`rounded-md border px-2 py-1 font-mono text-[11px] ${
                        checked ? "border-violet-500 bg-violet-500/15 text-violet-300" : "border-pg-border bg-pg-panel text-pg-muted"
                      }`}
                    >
                      {s}
                    </button>
                  );
                })}
              </div>
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Generate Scoped Key</Button>
            </form>
          </Card>
        )}
      </div>

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Active & Revoked API Keys</h2>
            <div className="space-y-2.5 text-xs">
              {keys.map((k) => (
                <div key={k.id} className="rounded-lg border border-pg-border bg-pg-panel p-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold text-pg-text">{k.name}</span>
                      <div className="font-mono text-[11px] text-pg-muted">{k.key_prefix}...</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={k.is_active ? "emerald" : "crimson"}>{k.is_active ? "ACTIVE" : "REVOKED"}</Badge>
                      {k.is_active && hasPermission("developer:write") && (
                        <Button size="sm" variant="danger" onClick={() => revokeKey(k.id)}><Trash2 className="h-3 w-3" /> Revoke</Button>
                      )}
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {(k.scopes || []).map((s: string) => <Badge key={s} variant="neutral">{s}</Badge>)}
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold">Redacted API Request Logs</h2>
            <div className="space-y-2 text-xs">
              {logs.map((l) => (
                <div key={l.id} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-medium">{l.method} {l.path}</span>
                    <Badge variant={l.status_code < 300 ? "emerald" : "crimson"}>{l.status_code} · {l.latency_ms}ms</Badge>
                  </div>
                  <pre className="mt-1.5 overflow-x-auto font-mono text-[10px] text-pg-muted">
                    Req: {JSON.stringify(l.redacted_request)}
                  </pre>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
