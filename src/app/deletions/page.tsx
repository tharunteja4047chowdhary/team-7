"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, FileJson, Play, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function DeletionsPage() {
  const { hasPermission } = useAuth();
  const [requests, setRequests] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [evidenceModal, setEvidenceModal] = useState<any>(null);
  const [manualTask, setManualTask] = useState<any>(null);
  const [manualNote, setManualNote] = useState("Confirmed manual ticket anonymization in Support Desk console.");

  const [newReq, setNewReq] = useState({
    subject_reference: "CUST-10492",
    subject_name: "Aarav Mehta",
    notes: "Customer requested deletion of eligible personal information.",
  });

  async function load() {
    setLoading(true);
    try {
      const data = await apiFetch<any[]>("/api/privacy-requests");
      setRequests(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function createRequest(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      const res = await apiFetch<any>("/api/privacy-requests", {
        method: "POST",
        body: JSON.stringify({ ...newReq, request_type: "DELETION" }),
      });
      setMessage(`Created deletion request ${res.request_code}.`);
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function runAction(url: string, body?: any) {
    setError("");
    setMessage("");
    try {
      await apiFetch(url, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function submitManualConfirm(e: React.FormEvent) {
    e.preventDefault();
    if (!manualTask) return;
    await runAction(`/api/deletion-tasks/${manualTask.id}/manual-confirm`, { confirmation_note: manualNote });
    setManualTask(null);
  }

  return (
    <AppShell>
      <PageHeader
        title="Data Deletion Orchestration"
        description="End-to-end 12-step DSAR erasure workflow with verification, policy exception checks, idempotent connector tasks, retries, and evidence generation."
        badge={<Badge variant="violet">Simulated ShopSphere Connectors</Badge>}
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}
      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      {hasPermission("deletion:create") && (
        <Card className="mb-6">
          <h2 className="mb-3 text-sm font-semibold">Initiate New Erasure Request</h2>
          <form onSubmit={createRequest} className="grid gap-3 text-xs sm:grid-cols-4">
            <input required value={newReq.subject_reference} onChange={(e) => setNewReq({ ...newReq, subject_reference: e.target.value })} placeholder="Subject Ref (e.g. CUST-10492)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2 font-mono" />
            <input value={newReq.subject_name} onChange={(e) => setNewReq({ ...newReq, subject_name: e.target.value })} placeholder="Customer Name (masked)" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
            <input value={newReq.notes} onChange={(e) => setNewReq({ ...newReq, notes: e.target.value })} placeholder="Request notes" className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
            <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Create Request</Button>
          </form>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-4">
          {requests.map((req) => (
            <Card key={req.id}>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-pg-border pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-pg-text">{req.request_code}</span>
                    <Badge variant="blue">{req.request_type}</Badge>
                    <Badge variant={req.status === "COMPLETED" ? "emerald" : req.status === "FAILED" || req.status === "REJECTED" ? "crimson" : "amber"}>
                      {req.status}
                    </Badge>
                    <Badge variant={req.verification_status === "VERIFIED" ? "emerald" : "amber"}>
                      Identity: {req.verification_status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-pg-muted">
                    Subject: <span className="font-mono text-pg-text">{req.subject_reference}</span> ({req.subject_name_masked}) · Affected Assets: {req.affected_asset_count} · Legal Exception Check: {req.legal_exception_check}
                  </p>
                  {req.notes && <p className="mt-1 text-xs text-pg-muted">{req.notes}</p>}
                </div>

                <div className="flex flex-wrap gap-2">
                  {req.verification_status !== "VERIFIED" && hasPermission("deletion:approve") && (
                    <Button size="sm" variant="secondary" onClick={() => runAction(`/api/privacy-requests/${req.id}/verify`, { verification_code: "OTP-OK" })}>
                      <ShieldCheck className="h-3.5 w-3.5" /> Verify Identity
                    </Button>
                  )}
                  {req.verification_status === "VERIFIED" && !req.approved_at && req.status !== "REJECTED" && hasPermission("deletion:approve") && (
                    <Button size="sm" onClick={() => runAction(`/api/privacy-requests/${req.id}/approve`)}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve Request
                    </Button>
                  )}
                  {req.approved_at && req.status !== "COMPLETED" && hasPermission("deletion:execute") && (
                    <Button size="sm" onClick={() => runAction(`/api/privacy-requests/${req.id}/execute`)}>
                      <Play className="h-3.5 w-3.5" /> Run Orchestration
                    </Button>
                  )}
                  {req.evidence_report && Object.keys(req.evidence_report).length > 0 && (
                    <Button size="sm" variant="secondary" onClick={() => setEvidenceModal(req)}>
                      <FileJson className="h-3.5 w-3.5" /> View Evidence
                    </Button>
                  )}
                </div>
              </div>

              {req.tasks?.length > 0 && (
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {req.tasks.map((t: any) => (
                    <div key={t.id} className="rounded-lg border border-pg-border bg-pg-panel p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="font-semibold text-pg-text">{t.system_name}</div>
                          <div className="font-mono text-[11px] text-pg-muted">{t.target_table}</div>
                        </div>
                        <div className="flex flex-col items-end gap-1">
                          <Badge variant={t.status === "COMPLETED" ? "emerald" : t.status === "FAILED" ? "crimson" : "amber"}>
                            {t.status}
                          </Badge>
                          {t.is_simulated && <span className="text-[10px] text-violet-400">Simulated Connector</span>}
                        </div>
                      </div>
                      <p className="mt-2 text-[11px] text-pg-muted">{t.result_summary}</p>
                      {t.error_message && <p className="mt-1 text-[11px] text-red-400">{t.error_message}</p>}
                      <div className="mt-2 flex gap-2">
                        {t.status === "FAILED" && hasPermission("deletion:execute") && (
                          <Button size="sm" variant="secondary" onClick={() => runAction(`/api/privacy-requests/${req.id}/execute?task_id=${t.id}`)}>
                            <RefreshCw className="h-3 w-3" /> Retry Idempotently
                          </Button>
                        )}
                        {t.status === "MANUAL_REVIEW_REQUIRED" && hasPermission("deletion:execute") && (
                          <Button size="sm" variant="secondary" onClick={() => setManualTask(t)}>
                            Confirm Manual Erasure
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      {manualTask && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-md">
            <h3 className="mb-2 text-sm font-semibold">Manual Erasure Confirmation: {manualTask.system_name}</h3>
            <p className="mb-3 text-xs text-pg-muted">
              Only confirm once the external system operator has verified erasure for {manualTask.target_table}.
            </p>
            <form onSubmit={submitManualConfirm} className="space-y-3 text-xs">
              <textarea required rows={3} value={manualNote} onChange={(e) => setManualNote(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel p-2.5" />
              <div className="flex justify-end gap-2">
                <Button type="button" size="sm" variant="secondary" onClick={() => setManualTask(null)}>Cancel</Button>
                <Button type="submit" size="sm">Confirm Manual Completion</Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {evidenceModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-2xl">
            <h3 className="mb-2 text-sm font-semibold">Deletion Evidence Report: {evidenceModal.request_code}</h3>
            <pre className="max-h-80 overflow-auto rounded-lg border border-pg-border bg-pg-panel p-3 font-mono text-[11px] text-pg-text">
              {JSON.stringify(evidenceModal.evidence_report, null, 2)}
            </pre>
            <div className="mt-4 flex justify-end">
              <Button size="sm" variant="secondary" onClick={() => setEvidenceModal(null)}>Close</Button>
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
