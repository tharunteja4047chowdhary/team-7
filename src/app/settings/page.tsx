"use client";

import React, { useEffect, useState } from "react";
import { Building2, Plus, Save } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function SettingsPage() {
  const { hasPermission, refreshSession } = useAuth();
  const [org, setOrg] = useState<any>(null);
  const [newOrgName, setNewOrgName] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    apiFetch("/api/organizations/current").then(setOrg);
  }, []);

  async function saveOrg(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/organizations/current", {
      method: "PUT",
      body: JSON.stringify({ name: org.name, industry: org.industry, region: org.region }),
    });
    setMessage("Organization settings updated.");
    await refreshSession();
  }

  async function createOrg(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/organizations", {
      method: "POST",
      body: JSON.stringify({ name: newOrgName }),
    });
    setNewOrgName("");
    setMessage("New isolated organization workspace created.");
    await refreshSession();
  }

  return (
    <AppShell>
      <PageHeader
        title="Organization Settings"
        description="Configure tenant metadata, regional governance defaults, or provision additional isolated organization workspaces."
      />
      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      {!org ? (
        <LoadingState />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <div className="mb-3 flex items-center gap-2">
              <Building2 className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold">Current Organization Profile</h2>
            </div>
            <form onSubmit={saveOrg} className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block text-pg-muted">Organization Name</label>
                <input value={org.name} onChange={(e) => setOrg({ ...org, name: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2" />
              </div>
              <div>
                <label className="mb-1 block text-pg-muted">Industry</label>
                <input value={org.industry} onChange={(e) => setOrg({ ...org, industry: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2" />
              </div>
              <div>
                <label className="mb-1 block text-pg-muted">Primary Data Region</label>
                <input value={org.region} onChange={(e) => setOrg({ ...org, region: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2 font-mono" />
              </div>
              {hasPermission("org:write") && (
                <Button type="submit" size="sm"><Save className="h-3.5 w-3.5" /> Save Changes</Button>
              )}
            </form>
          </Card>

          {hasPermission("org:write") && (
            <Card>
              <h2 className="mb-3 text-sm font-semibold">Provision New Isolated Organization</h2>
              <p className="mb-3 text-xs text-pg-muted">
                Creates a brand-new tenant boundary with dedicated policies, inventory, and audit chain.
              </p>
              <form onSubmit={createOrg} className="space-y-3 text-xs">
                <input required value={newOrgName} onChange={(e) => setNewOrgName(e.target.value)} placeholder="New Organization Name" className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2" />
                <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Create Organization</Button>
              </form>
            </Card>
          )}
        </div>
      )}
    </AppShell>
  );
}
