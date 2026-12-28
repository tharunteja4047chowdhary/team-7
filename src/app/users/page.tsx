"use client";

import React, { useEffect, useState } from "react";
import { MailPlus, Users } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function UsersPage() {
  const { hasPermission } = useAuth();
  const [members, setMembers] = useState<any[]>([]);
  const [invites, setInvites] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("privacy_officer");
  const [message, setMessage] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [m, i, r] = await Promise.all([
        apiFetch<any[]>("/api/organizations/members"),
        apiFetch<any[]>("/api/organizations/invitations"),
        apiFetch<any[]>("/api/organizations/roles"),
      ]);
      setMembers(m);
      setInvites(i);
      setRoles(r);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function sendInvite(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<any>("/api/organizations/invitations", {
      method: "POST",
      body: JSON.stringify({ email: inviteEmail, role_slug: inviteRole }),
    });
    setMessage(`Invitation issued for ${res.email}. Token: ${res.token}`);
    setInviteEmail("");
    await load();
  }

  async function changeRole(memberId: string, roleSlug: string) {
    await apiFetch(`/api/organizations/members/${memberId}`, {
      method: "PUT",
      body: JSON.stringify({ role_slug: roleSlug }),
    });
    setMessage("Member role updated.");
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="User & Role Management"
        description="Invite organization members and assign least-privilege RBAC roles enforced on all backend endpoints."
      />
      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      {hasPermission("users:manage") && (
        <Card className="mb-6">
          <div className="mb-3 flex items-center gap-2">
            <MailPlus className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold">Invite Organization Member</h2>
          </div>
          <form onSubmit={sendInvite} className="grid gap-3 text-xs sm:grid-cols-4">
            <input type="email" required value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="colleague@company.com" className="rounded-lg border border-pg-border bg-pg-panel px-3 py-2 sm:col-span-2" />
            <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-2">
              {roles.map((r) => <option key={r.slug} value={r.slug}>{r.name}</option>)}
            </select>
            <Button type="submit" size="sm">Send Invitation</Button>
          </form>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <div className="mb-3 flex items-center gap-2">
              <Users className="h-4 w-4 text-blue-400" />
              <h2 className="text-sm font-semibold">Organization Members ({members.length})</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-pg-border text-pg-muted">
                  <tr>
                    <th className="py-2 pr-3">Name & Email</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-pg-border">
                  {members.map((m) => (
                    <tr key={m.member_id}>
                      <td className="py-2.5 pr-3">
                        <div className="font-medium">{m.full_name}</div>
                        <div className="font-mono text-[11px] text-pg-muted">{m.email}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        {hasPermission("users:manage") ? (
                          <select value={m.role_slug} onChange={(e) => changeRole(m.member_id, e.target.value)} className="rounded border border-pg-border bg-pg-panel px-2 py-1 text-xs">
                            {roles.map((r) => <option key={r.slug} value={r.slug}>{r.name}</option>)}
                          </select>
                        ) : (
                          <Badge variant="violet">{m.role_name}</Badge>
                        )}
                      </td>
                      <td className="py-2.5"><Badge variant="emerald">{m.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold">Invitations</h2>
            <div className="space-y-2 text-xs">
              {invites.length === 0 ? (
                <p className="text-pg-muted">No pending invitations.</p>
              ) : (
                invites.map((i) => (
                  <div key={i.id} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-mono">{i.email}</span>
                      <Badge variant={i.status === "ACCEPTED" ? "emerald" : "amber"}>{i.status}</Badge>
                    </div>
                    <div className="mt-1 text-[11px] text-pg-muted">Role: {i.role_name}</div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
