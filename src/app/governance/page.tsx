"use client";

import React, { useEffect, useState } from "react";
import { Check, KeyRound, Plus, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function GovernancePage() {
  const { hasPermission, session } = useAuth();
  const [members, setMembers] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [reqRole, setReqRole] = useState("privacy_officer");
  const [justification, setJustification] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [m, a, r] = await Promise.all([
        apiFetch<any[]>("/api/organizations/members"),
        apiFetch<any[]>("/api/organizations/access-approvals"),
        apiFetch<any[]>("/api/organizations/roles"),
      ]);
      setMembers(m);
      setApprovals(a);
      setRoles(r);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function submitElevation(e: React.FormEvent) {
    e.preventDefault();
    if (!session) return;
    await apiFetch("/api/organizations/access-approvals", {
      method: "POST",
      body: JSON.stringify({
        target_user_id: session.user.id,
        requested_role_slug: reqRole,
        resource_scope: ["*"],
        justification,
      }),
    });
    setJustification("");
    await load();
  }

  async function decide(id: string, decision: "APPROVED" | "REJECTED") {
    await apiFetch(`/api/organizations/access-approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Access Control & Governance"
        description="Least-privilege RBAC assignments, resource scopes, approval provenance, and privilege elevation workflows."
      />

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Active Organizational Access Matrix</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-pg-border text-pg-muted">
                  <tr>
                    <th className="py-2 pr-3">Identity</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Permission Group</th>
                    <th className="py-2 pr-3">Resource Scope</th>
                    <th className="py-2 pr-3">Approved By</th>
                    <th className="py-2 pr-3">Granted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-pg-border">
                  {members.map((m) => (
                    <tr key={m.member_id}>
                      <td className="py-2.5 pr-3">
                        <div className="font-medium text-pg-text">{m.full_name}</div>
                        <div className="font-mono text-[11px] text-pg-muted">{m.email}</div>
                      </td>
                      <td className="py-2.5 pr-3"><Badge variant="violet">{m.role_name}</Badge></td>
                      <td className="py-2.5 pr-3">{m.permission_group}</td>
                      <td className="py-2.5 pr-3 font-mono text-[11px]">{(m.resource_scope || []).join(", ")}</td>
                      <td className="py-2.5 pr-3 font-mono text-[11px] text-pg-muted">{m.approved_by}</td>
                      <td className="py-2.5 pr-3 text-pg-muted">{new Date(m.granted_at).toLocaleDateString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="mb-3 text-sm font-semibold">Access Approval Queue</h2>
              <div className="space-y-3">
                {approvals.map((a) => (
                  <div key={a.id} className="rounded-lg border border-pg-border bg-pg-panel p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{a.target_email} → {a.requested_role_slug}</span>
                      <Badge variant={a.status === "APPROVED" ? "emerald" : a.status === "REJECTED" ? "crimson" : "amber"}>
                        {a.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-pg-muted">{a.justification}</p>
                    {a.status === "PENDING" && hasPermission("governance:approve") && (
                      <div className="mt-2.5 flex gap-2">
                        <Button size="sm" onClick={() => decide(a.id, "APPROVED")}><Check className="h-3.5 w-3.5" /> Approve</Button>
                        <Button size="sm" variant="danger" onClick={() => decide(a.id, "REJECTED")}><X className="h-3.5 w-3.5" /> Reject</Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Card>

            {hasPermission("governance:write") && (
              <Card>
                <div className="mb-3 flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-violet-400" />
                  <h2 className="text-sm font-semibold">Request Access Scope Change</h2>
                </div>
                <form onSubmit={submitElevation} className="space-y-3 text-xs">
                  <select value={reqRole} onChange={(e) => setReqRole(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2">
                    {roles.map((r) => <option key={r.slug} value={r.slug}>{r.name}</option>)}
                  </select>
                  <textarea
                    required
                    rows={3}
                    value={justification}
                    onChange={(e) => setJustification(e.target.value)}
                    placeholder="Business justification for access elevation..."
                    className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2"
                  />
                  <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Submit for Approval</Button>
                </form>
              </Card>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
