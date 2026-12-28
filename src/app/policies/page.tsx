"use client";

import React, { useEffect, useState } from "react";
import { Play, Plus, Power, Scale } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function PoliciesPage() {
  const { hasPermission } = useAuth();
  const [policies, setPolicies] = useState<any[]>([]);
  const [evaluations, setEvaluations] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [playgroundJson, setPlaygroundJson] = useState(
    JSON.stringify({ data_category: "Email", processing_purpose: "Marketing", consent_status: "WITHDRAWN" }, null, 2)
  );
  const [evalResult, setEvalResult] = useState<any>(null);
  const [error, setError] = useState("");

  const [newPolicy, setNewPolicy] = useState({
    code: "POL-CUS-004",
    name: "Block Unverified Analytics Phone Export",
    framework: "DPDP",
    effect: "DENY",
    field: "data_category",
    operator: "equals",
    value: "Phone",
    explanation_template: "Phone numbers require explicit purpose alignment prior to export.",
  });

  async function load() {
    setLoading(true);
    try {
      const [p, ev] = await Promise.all([
        apiFetch<any[]>("/api/policies"),
        apiFetch<any[]>("/api/policies/evaluations"),
      ]);
      setPolicies(p);
      setEvaluations(ev);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function runPlayground() {
    setError("");
    try {
      const parsed = JSON.parse(playgroundJson);
      const res = await apiFetch("/api/policies/evaluate", {
        method: "POST",
        body: JSON.stringify({ context: parsed }),
      });
      setEvalResult(res);
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function createPolicy(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/policies", {
        method: "POST",
        body: JSON.stringify({
          code: newPolicy.code,
          name: newPolicy.name,
          framework: newPolicy.framework,
          effect: newPolicy.effect,
          conditions_json: {
            logic: "AND",
            rules: [{ field: newPolicy.field, operator: newPolicy.operator, value: newPolicy.value }],
          },
          explanation_template: newPolicy.explanation_template,
          activate: true,
        }),
      });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function togglePolicy(id: string) {
    await apiFetch(`/api/policies/${id}/toggle`, { method: "POST" });
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Developer-First Privacy Policy Engine"
        description="Structured, versioned privacy policies with zero arbitrary code execution and real-time decision explanations."
        badge={<Badge variant="violet"><Scale className="h-3 w-3" /> Structured Rule AST</Badge>}
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}

      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold">Policy Testing Playground</h2>
          <p className="mb-3 text-xs text-pg-muted">
            Submit a JSON processing context to evaluate active organizational policies and inspect ALLOW / DENY / REQUIRE_REVIEW decisions.
          </p>
          <textarea
            rows={5}
            value={playgroundJson}
            onChange={(e) => setPlaygroundJson(e.target.value)}
            className="w-full rounded-lg border border-pg-border bg-pg-panel p-3 font-mono text-xs text-pg-text"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            {hasPermission("policies:evaluate") && (
              <Button size="sm" onClick={runPlayground}><Play className="h-3.5 w-3.5" /> Evaluate Context</Button>
            )}
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setPlaygroundJson(JSON.stringify({ data_category: "Email", processing_purpose: "Marketing", consent_status: "GRANTED" }, null, 2))}
            >
              Load Granted Preset
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setPlaygroundJson(JSON.stringify({ sensitivity_classification: "Restricted", actor_role: "developer" }, null, 2))}
            >
              Load Restricted Preset
            </Button>
          </div>
          {evalResult && (
            <div className="mt-4 rounded-lg border border-pg-border bg-pg-panel p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold">Decision</span>
                <Badge variant={evalResult.decision === "ALLOW" ? "emerald" : evalResult.decision === "DENY" ? "crimson" : "amber"}>
                  {evalResult.decision}
                </Badge>
              </div>
              <p className="mt-2 text-pg-text">{evalResult.explanation}</p>
            </div>
          )}
        </Card>

        {hasPermission("policies:write") && (
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Create Structured Privacy Policy</h2>
            <form onSubmit={createPolicy} className="space-y-2.5 text-xs">
              <div className="grid gap-2 sm:grid-cols-2">
                <input required value={newPolicy.code} onChange={(e) => setNewPolicy({ ...newPolicy, code: e.target.value })} placeholder="Code (POL-XXX)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
                <select value={newPolicy.effect} onChange={(e) => setNewPolicy({ ...newPolicy, effect: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                  <option value="DENY">Effect: DENY</option>
                  <option value="REQUIRE_REVIEW">Effect: REQUIRE_REVIEW</option>
                  <option value="ALLOW">Effect: ALLOW</option>
                </select>
              </div>
              <input required value={newPolicy.name} onChange={(e) => setNewPolicy({ ...newPolicy, name: e.target.value })} placeholder="Policy Name" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
              <div className="grid gap-2 sm:grid-cols-3">
                <input value={newPolicy.field} onChange={(e) => setNewPolicy({ ...newPolicy, field: e.target.value })} placeholder="Field" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
                <select value={newPolicy.operator} onChange={(e) => setNewPolicy({ ...newPolicy, operator: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                  {["equals", "not_equals", "contains", "in", "not_in"].map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
                <input value={newPolicy.value} onChange={(e) => setNewPolicy({ ...newPolicy, value: e.target.value })} placeholder="Value" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
              </div>
              <input required value={newPolicy.explanation_template} onChange={(e) => setNewPolicy({ ...newPolicy, explanation_template: e.target.value })} placeholder="Decision explanation template" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Publish & Activate Policy</Button>
            </form>
          </Card>
        )}
      </div>

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Configured Policies ({policies.length})</h2>
            <div className="space-y-3">
              {policies.map((p) => (
                <div key={p.id} className="rounded-lg border border-pg-border bg-pg-panel p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="font-mono font-semibold text-violet-400">{p.code}</span>{" "}
                      <span className="font-medium text-pg-text">{p.name}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge variant={p.effect === "DENY" ? "crimson" : p.effect === "REQUIRE_REVIEW" ? "amber" : "emerald"}>{p.effect}</Badge>
                      <Badge variant={p.status === "ACTIVE" ? "emerald" : "neutral"}>v{p.current_version} · {p.status}</Badge>
                    </div>
                  </div>
                  <p className="mt-1.5 text-pg-muted">{p.explanation_template}</p>
                  <pre className="mt-2 overflow-x-auto rounded bg-pg-bg p-2 font-mono text-[10px] text-pg-muted">
                    {JSON.stringify(p.conditions_json)}
                  </pre>
                  {hasPermission("policies:write") && (
                    <div className="mt-2 flex justify-end">
                      <Button size="sm" variant="secondary" onClick={() => togglePolicy(p.id)}>
                        <Power className="h-3 w-3" /> {p.status === "ACTIVE" ? "Deactivate" : "Activate"}
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold">Recent Policy Evaluations & Violations</h2>
            <div className="space-y-2.5">
              {evaluations.map((ev) => (
                <div key={ev.id} className="rounded-lg border border-pg-border bg-pg-panel p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-pg-text">{ev.matched_rule}</span>
                    <Badge variant={ev.decision === "ALLOW" ? "emerald" : ev.decision === "DENY" ? "crimson" : "amber"}>
                      {ev.decision}
                    </Badge>
                  </div>
                  <div className="mt-1 text-pg-muted">{ev.explanation}</div>
                  <div className="mt-1 text-[10px] text-pg-muted">Actor: {ev.evaluated_by}</div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
