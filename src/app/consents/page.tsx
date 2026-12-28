"use client";

import React, { useEffect, useState } from "react";
import { Clock, Plus, RotateCcw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function ConsentsPage() {
  const { hasPermission } = useAuth();
  const [purposes, setPurposes] = useState<any[]>([]);
  const [records, setRecords] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [timeline, setTimeline] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const [newPurpose, setNewPurpose] = useState({ code: "", name: "", category: "Marketing", legal_basis: "Consent" });
  const [newConsent, setNewConsent] = useState({ purpose_id: "", subject_reference: "CUST-10510", subject_email: "riya@example.net" });

  async function load() {
    setLoading(true);
    try {
      const [p, r] = await Promise.all([
        apiFetch<any[]>("/api/consents/purposes"),
        apiFetch<any[]>(`/api/consents?status_filter=${statusFilter}`),
      ]);
      setPurposes(p);
      if (p.length && !newConsent.purpose_id) setNewConsent((c) => ({ ...c, purpose_id: p[0].id }));
      setRecords(r);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [statusFilter]);

  async function createPurpose(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/consents/purposes", { method: "POST", body: JSON.stringify(newPurpose) });
    setNewPurpose({ code: "", name: "", category: "Marketing", legal_basis: "Consent" });
    await load();
  }

  async function grantConsent(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/consents", { method: "POST", body: JSON.stringify(newConsent) });
    await load();
  }

  async function withdrawConsent(id: string) {
    await apiFetch("/api/consents/withdraw", { method: "POST", body: JSON.stringify({ consent_id: id }) });
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Consent Management"
        description="Manage processing purposes, legal bases (Consent vs Contract), versions, expirations, and withdrawal timelines."
      />

      {hasPermission("consent:write") && (
        <div className="mb-6 grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="mb-3 text-sm font-semibold">Create Consent Purpose</h2>
            <form onSubmit={createPurpose} className="grid gap-2.5 text-xs sm:grid-cols-2">
              <input required value={newPurpose.code} onChange={(e) => setNewPurpose({ ...newPurpose, code: e.target.value })} placeholder="Code (e.g. SMS_PROMO)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
              <input required value={newPurpose.name} onChange={(e) => setNewPurpose({ ...newPurpose, name: e.target.value })} placeholder="Purpose name" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
              <select value={newPurpose.legal_basis} onChange={(e) => setNewPurpose({ ...newPurpose, legal_basis: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                {["Consent", "Contract", "Legal Obligation", "Legitimate Interest"].map((b) => <option key={b} value={b}>Legal Basis: {b}</option>)}
              </select>
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Add Purpose</Button>
            </form>
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold">Record Consent Event</h2>
            <form onSubmit={grantConsent} className="grid gap-2.5 text-xs sm:grid-cols-2">
              <select value={newConsent.purpose_id} onChange={(e) => setNewConsent({ ...newConsent, purpose_id: e.target.value })} className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                {purposes.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.active_version})</option>)}
              </select>
              <input required value={newConsent.subject_reference} onChange={(e) => setNewConsent({ ...newConsent, subject_reference: e.target.value })} placeholder="Subject Reference" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
              <input value={newConsent.subject_email} onChange={(e) => setNewConsent({ ...newConsent, subject_email: e.target.value })} placeholder="Subject email (masked on save)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Record Consent</Button>
            </form>
          </Card>
        </div>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Consent Ledger</h2>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-1.5 text-xs">
              {["ALL", "GRANTED", "WITHDRAWN", "EXPIRED"].map((s) => <option key={s} value={s}>Status: {s}</option>)}
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-pg-border text-pg-muted">
                <tr>
                  <th className="py-2 pr-3">Subject</th>
                  <th className="py-2 pr-3">Purpose & Legal Basis</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Version</th>
                  <th className="py-2 pr-3">Evidence Ref</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-pg-border">
                {records.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-3">
                      <div className="font-mono font-medium">{r.subject_reference}</div>
                      <div className="font-mono text-[11px] text-pg-muted">{r.subject_email_masked}</div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div>{r.purpose_name}</div>
                      <div className="text-[11px] text-pg-muted">{r.legal_basis} · {r.collection_method}</div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={r.status === "GRANTED" ? "emerald" : r.status === "WITHDRAWN" ? "crimson" : "amber"}>
                        {r.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 font-mono">{r.consent_version}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-pg-muted">{r.evidence_reference}</td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        <Button size="sm" variant="ghost" onClick={() => setTimeline(r)}>
                          <Clock className="h-3.5 w-3.5" /> Timeline
                        </Button>
                        {r.status === "GRANTED" && hasPermission("consent:withdraw") && (
                          <Button size="sm" variant="danger" onClick={() => withdrawConsent(r.id)}>
                            <RotateCcw className="h-3.5 w-3.5" /> Withdraw
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {timeline && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-md">
            <h3 className="mb-3 text-sm font-semibold">Consent History Timeline ({timeline.subject_reference})</h3>
            <div className="space-y-2 text-xs">
              {(timeline.history || []).map((h: any, idx: number) => (
                <div key={idx} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                  <div className="font-semibold text-violet-400">{h.action}</div>
                  <div className="text-pg-muted">{h.timestamp}</div>
                </div>
              ))}
            </div>
            <div className="mt-4 flex justify-end">
              <Button size="sm" variant="secondary" onClick={() => setTimeline(null)}>Close</Button>
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
