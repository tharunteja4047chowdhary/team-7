"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function PrivacyRequestsPage() {
  const [requests, setRequests] = useState<any[]>([]);
  const [filter, setFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch<any[]>(`/api/privacy-requests?status_filter=${filter}`)
      .then(setRequests)
      .finally(() => setLoading(false));
  }, [filter]);

  return (
    <AppShell>
      <PageHeader
        title="Privacy Request Management"
        description="Track Access, Correction, and Deletion DSAR requests across verification, review, and completion SLAs."
        actions={
          <Link href="/deletions" className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3.5 py-2 text-xs font-medium text-white">
            Open Orchestrator <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        }
      />

      <Card className="mb-4">
        <div className="flex flex-wrap gap-2">
          {["ALL", "VERIFICATION_PENDING", "UNDER_REVIEW", "APPROVED", "PARTIALLY_COMPLETED", "COMPLETED", "FAILED"].map((st) => (
            <button
              key={st}
              onClick={() => setFilter(st)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                filter === st ? "border-violet-500 bg-violet-500/15 text-violet-300" : "border-pg-border bg-pg-panel text-pg-muted"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </Card>

      {loading ? (
        <LoadingState />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-pg-border text-pg-muted">
                <tr>
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Subject</th>
                  <th className="py-2 pr-3">Verification</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Tasks</th>
                  <th className="py-2">Submitted</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-pg-border">
                {requests.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-3 font-mono font-semibold">{r.request_code}</td>
                    <td className="py-2.5 pr-3"><Badge variant="blue">{r.request_type}</Badge></td>
                    <td className="py-2.5 pr-3 font-mono">{r.subject_reference}</td>
                    <td className="py-2.5 pr-3"><Badge variant={r.verification_status === "VERIFIED" ? "emerald" : "amber"}>{r.verification_status}</Badge></td>
                    <td className="py-2.5 pr-3"><Badge variant={r.status === "COMPLETED" ? "emerald" : "amber"}>{r.status}</Badge></td>
                    <td className="py-2.5 pr-3">{r.tasks?.length || 0} system tasks</td>
                    <td className="py-2.5 text-pg-muted">{new Date(r.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </AppShell>
  );
}
