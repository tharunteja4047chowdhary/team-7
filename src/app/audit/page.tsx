"use client";

import React, { useEffect, useState } from "react";
import { Download, Search, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch, downloadWithAuth } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function AuditPage() {
  const { hasPermission } = useAuth();
  const [events, setEvents] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [verification, setVerification] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const params = search ? `?search=${encodeURIComponent(search)}` : "";
      const [ev, ver] = await Promise.all([
        apiFetch<any[]>(`/api/audit/events${params}`),
        apiFetch<any>("/api/audit/verify"),
      ]);
      setEvents(ev);
      setVerification(ver);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <AppShell>
      <PageHeader
        title="Tamper-Evident Audit Explorer"
        description="Sequential SHA-256 hash-chained ledger providing application-level tamper evidence across all privacy operations."
        actions={
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={load}>
              <ShieldCheck className="h-3.5 w-3.5" /> Verify Hash Chain
            </Button>
            {hasPermission("audit:export") && (
              <Button size="sm" onClick={() => downloadWithAuth("/api/audit/export", "privacyguard-audit-evidence.json")}>
                <Download className="h-3.5 w-3.5" /> Export Evidence
              </Button>
            )}
          </div>
        }
      />

      {verification && (
        <Card className={`mb-4 ${verification.verified ? "border-emerald-500/40" : "border-red-500/40"}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs">
              <Badge variant={verification.verified ? "emerald" : "crimson"}>
                {verification.verified ? "HASH CHAIN VERIFIED" : "CHAIN INTEGRITY MISMATCH"}
              </Badge>
              <span className="text-pg-text font-medium">{verification.checked_events} sequential audit records checked</span>
            </div>
          </div>
          <p className="mt-2 text-[11px] text-pg-muted">{verification.integrity_note}</p>
        </Card>
      )}

      <Card className="mb-4">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-pg-muted" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Filter by action, actor email, or resource reference..."
              className="w-full rounded-lg border border-pg-border bg-pg-panel py-1.5 pl-8 pr-3 text-xs"
            />
          </div>
          <Button size="sm" variant="secondary" onClick={load}>Filter</Button>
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
                  <th className="py-2 pr-3">Seq</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Actor</th>
                  <th className="py-2 pr-3">Resource</th>
                  <th className="py-2 pr-3">Prev Hash</th>
                  <th className="py-2 pr-3">Current Hash</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-pg-border">
                {events.map((e) => (
                  <tr key={e.id}>
                    <td className="py-2.5 pr-3 font-mono text-pg-muted">#{e.sequence_number}</td>
                    <td className="py-2.5 pr-3 font-mono font-medium text-pg-text">{e.action}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">{e.actor_email}</td>
                    <td className="py-2.5 pr-3">{e.resource_type}: {e.resource_reference}</td>
                    <td className="py-2.5 pr-3 font-mono text-[10px] text-pg-muted">{e.previous_event_hash.slice(0, 12)}...</td>
                    <td className="py-2.5 pr-3 font-mono text-[10px] text-violet-400">{e.current_event_hash.slice(0, 12)}...</td>
                    <td className="py-2.5 text-[11px] text-pg-muted">{new Date(e.created_at).toLocaleString()}</td>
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
