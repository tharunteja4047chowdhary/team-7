"use client";

import React, { useEffect, useState } from "react";
import { Lock, Plus, RotateCcw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function IndividualPortalPage() {
  const [data, setData] = useState<any>(null);
  const [reqType, setReqType] = useState("ACCESS");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    try {
      const res = await apiFetch("/api/portal/summary");
      setData(res);
    } catch (e: any) {
      setError(e.message);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function withdraw(consentId: string) {
    setError("");
    try {
      await apiFetch("/api/portal/consents/withdraw", {
        method: "POST",
        body: JSON.stringify({ consent_id: consentId }),
      });
      setMessage("Consent preference updated.");
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function submitRequest(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await apiFetch<any>("/api/portal/requests", {
        method: "POST",
        body: JSON.stringify({ request_type: reqType, notes }),
      });
      setMessage(`Submitted ${reqType} request (${res.request_code}).`);
      setNotes("");
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Individual Privacy Portal"
        description="Authenticated self-service portal to review collected data categories, manage consent preferences, and submit privacy rights requests."
        badge={
          data && (
            <Badge variant="emerald">
              <Lock className="h-3 w-3" /> Verified Identity: {data.subject_reference}
            </Badge>
          )
        }
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}
      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      {!data ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <Card>
            <h2 className="mb-2 text-sm font-semibold">Categories of Personal Information Held</h2>
            <div className="flex flex-wrap gap-2">
              {data.personal_data_categories.map((c: string) => (
                <Badge key={c} variant="violet">{c}</Badge>
              ))}
            </div>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <h2 className="mb-3 text-sm font-semibold">Your Consent Preferences</h2>
              <div className="space-y-3 text-xs">
                {data.consents.map((c: any) => (
                  <div key={c.id} className="rounded-lg border border-pg-border bg-pg-panel p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-pg-text">{c.purpose_name}</span>
                      <Badge variant={c.status === "GRANTED" ? "emerald" : "crimson"}>{c.status}</Badge>
                    </div>
                    <p className="mt-1 text-pg-muted">{c.purpose_description}</p>
                    <div className="mt-2 flex items-center justify-between text-[11px] text-pg-muted">
                      <span>Legal basis: {c.legal_basis} · {c.consent_version}</span>
                      {c.status === "GRANTED" && c.legal_basis !== "Contract" && (
                        <Button size="sm" variant="danger" onClick={() => withdraw(c.id)}>
                          <RotateCcw className="h-3 w-3" /> Withdraw Consent
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <div className="space-y-4">
              <Card>
                <h2 className="mb-3 text-sm font-semibold">Submit Privacy Rights Request</h2>
                <form onSubmit={submitRequest} className="space-y-3 text-xs">
                  <select value={reqType} onChange={(e) => setReqType(e.target.value)} className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2">
                    <option value="ACCESS">Access My Data (DSAR Export)</option>
                    <option value="CORRECTION">Correct My Personal Information</option>
                    <option value="DELETION">Delete Eligible Personal Data</option>
                  </select>
                  <textarea
                    required
                    rows={3}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Provide details for your request..."
                    className="w-full rounded-lg border border-pg-border bg-pg-panel px-3 py-2"
                  />
                  <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Submit Authenticated Request</Button>
                </form>
              </Card>

              <Card>
                <h2 className="mb-3 text-sm font-semibold">Your Request History</h2>
                <div className="space-y-2.5 text-xs">
                  {data.requests.map((r: any) => (
                    <div key={r.id} className="rounded-lg border border-pg-border bg-pg-panel p-3">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold">{r.request_code} ({r.request_type})</span>
                        <Badge variant={r.status === "COMPLETED" ? "emerald" : "amber"}>{r.status}</Badge>
                      </div>
                      <p className="mt-1 text-pg-muted">{r.notes}</p>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
