"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Lock, Play, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function RetentionPage() {
  const { hasPermission } = useAuth();
  const [rules, setRules] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [newRule, setNewRule] = useState({ name: "", data_category: "Email", retention_days: 365, action_type: "ANONYMIZE" });

  async function load() {
    setLoading(true);
    try {
      const [r, t] = await Promise.all([
        apiFetch<any[]>("/api/retention/rules"),
        apiFetch<any[]>("/api/retention/tasks"),
      ]);
      setRules(r);
      setTasks(t);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function createRule(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/retention/rules", { method: "POST", body: JSON.stringify(newRule) });
      setNewRule({ name: "", data_category: "Email", retention_days: 365, action_type: "ANONYMIZE" });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function actionTask(id: string, endpoint: string) {
    setError("");
    try {
      await apiFetch(`/api/retention/tasks/${id}/${endpoint}`, { method: "POST" });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Data Retention Management"
        description="Enforce retention schedules with mandatory legal-hold and Privacy Officer approval checks before archival, anonymization, or deletion."
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}

      {hasPermission("retention:write") && (
        <Card className="mb-6">
          <h2 className="mb-3 text-sm font-semibold">Create Retention Rule</h2>
          <form onSubmit={createRule} className="grid gap-3 text-xs sm:grid-cols-5">
            <input required value={newRule.name} onChange={(e) => setNewRule({ ...newRule, name: e.target.value })} placeholder="Rule name" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 sm:col-span-2" />
            <select value={newRule.data_category} onChange={(e) => setNewRule({ ...newRule, data_category: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
              {["Email", "Phone", "Name", "IP Address", "Financial", "Address"].map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select value={newRule.action_type} onChange={(e) => setNewRule({ ...newRule, action_type: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
              <option value="ANONYMIZE">ANONYMIZE</option>
              <option value="ARCHIVE">ARCHIVE</option>
              <option value="DELETE">DELETE</option>
            </select>
            <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Add Rule ({newRule.retention_days}d)</Button>
          </form>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Configured Retention Rules</h2>
            <div className="space-y-2.5 text-xs">
              {rules.map((r) => (
                <div key={r.id} className="rounded-lg border border-pg-border bg-pg-panel p-3">
                  <div className="font-medium text-pg-text">{r.name}</div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    <Badge variant="violet">{r.data_category}</Badge>
                    <Badge variant="blue">{r.retention_days} days</Badge>
                    <Badge variant="neutral">{r.action_type}</Badge>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card className="lg:col-span-2">
            <h2 className="mb-3 text-sm font-semibold">Expiration & Approval Queue</h2>
            <div className="space-y-3">
              {tasks.map((t) => (
                <div key={t.id} className="rounded-lg border border-pg-border bg-pg-panel p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono font-semibold text-pg-text">{t.record_batch_ref}</span>
                      <span className="ml-2 text-pg-muted">({t.records_affected} records · {t.rule_name})</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {t.legal_hold_active && <Badge variant="crimson"><Lock className="h-3 w-3" /> Legal Hold</Badge>}
                      <Badge variant={t.status === "EXECUTED" ? "emerald" : t.status === "BLOCKED_LEGAL_HOLD" ? "crimson" : "amber"}>
                        {t.status}
                      </Badge>
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-pg-muted">
                    <span>Action: <strong className="text-pg-text">{t.action_type}</strong> · Expires: {new Date(t.expiration_date).toLocaleDateString()}</span>
                    <div className="flex gap-2">
                      {hasPermission("retention:approve") && (
                        <Button size="sm" variant="secondary" onClick={() => actionTask(t.id, "toggle-hold")}>
                          {t.legal_hold_active ? "Release Hold" : "Place Legal Hold"}
                        </Button>
                      )}
                      {t.status === "APPROVAL_REQUIRED" && !t.legal_hold_active && hasPermission("retention:approve") && (
                        <Button size="sm" onClick={() => actionTask(t.id, "approve")}>
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </Button>
                      )}
                      {t.status === "APPROVED" && !t.legal_hold_active && hasPermission("retention:execute") && (
                        <Button size="sm" onClick={() => actionTask(t.id, "execute")}>
                          <Play className="h-3.5 w-3.5" /> Execute Action
                        </Button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
