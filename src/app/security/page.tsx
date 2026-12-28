"use client";

import React, { useEffect, useState } from "react";
import { Activity, CheckCircle2, MessageSquarePlus, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function SecurityPage() {
  const { hasPermission } = useAuth();
  const [alerts, setAlerts] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [simRecords, setSimRecords] = useState(3200);
  const [simAction, setSimAction] = useState("BULK_EXPORT");

  async function load() {
    setLoading(true);
    try {
      const [a, e] = await Promise.all([
        apiFetch<any[]>("/api/security/alerts"),
        apiFetch<any[]>("/api/security/events"),
      ]);
      setAlerts(a);
      setEvents(e);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function simulate() {
    await apiFetch("/api/security/simulate-event", {
      method: "POST",
      body: JSON.stringify({
        actor_identity: "bi-export-job@shopsphere.demo",
        actor_type: "SERVICE",
        resource_name: "public.customers",
        action: simAction,
        records_accessed: Number(simRecords),
        outcome: "ALLOWED",
      }),
    });
    await load();
  }

  async function updateAlert(id: string, body: any) {
    await apiFetch(`/api/security/alerts/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
    setNoteInputs((prev) => ({ ...prev, [id]: "" }));
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Suspicious Access Detection"
        description="Explainable rule-based + scikit-learn IsolationForest anomaly monitoring. Anomalies require analyst triage and are not labeled confirmed attacks."
        badge={<Badge variant="violet"><Activity className="h-3 w-3" /> Rules + IsolationForest</Badge>}
      />

      {hasPermission("security:investigate") && (
        <Card className="mb-6">
          <h2 className="mb-3 text-sm font-semibold">Evaluate / Simulate Access Telemetry Event</h2>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <select value={simAction} onChange={(e) => setSimAction(e.target.value)} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-2">
              <option value="BULK_EXPORT">Action: BULK_EXPORT</option>
              <option value="PERMISSION_CHANGE">Action: PERMISSION_CHANGE</option>
              <option value="READ">Action: READ</option>
            </select>
            <input
              type="number"
              value={simRecords}
              onChange={(e) => setSimRecords(Number(e.target.value))}
              className="w-40 rounded-lg border border-pg-border bg-pg-panel px-3 py-2"
              placeholder="Records accessed"
            />
            <Button size="sm" onClick={simulate}>
              <ShieldAlert className="h-3.5 w-3.5" /> Evaluate with Anomaly Engine
            </Button>
          </div>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-4">
            <h2 className="text-sm font-semibold">Security Investigation Queue ({alerts.length})</h2>
            {alerts.map((a) => (
              <Card key={a.id}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={a.severity === "CRITICAL" || a.severity === "HIGH" ? "crimson" : "amber"}>{a.severity}</Badge>
                    <span className="text-xs font-semibold">{a.event_type}</span>
                  </div>
                  <Badge variant={a.investigation_status === "RESOLVED" || a.investigation_status === "FALSE_POSITIVE" ? "emerald" : "blue"}>
                    {a.investigation_status}
                  </Badge>
                </div>
                <div className="mt-2 text-xs text-pg-muted">
                  Actor: <span className="font-mono text-pg-text">{a.actor_identity}</span> · Resource: <span className="font-mono text-pg-text">{a.related_resource}</span>
                </div>
                <p className="mt-2 text-xs text-pg-text">{a.detection_reason}</p>
                <p className="mt-1 text-[11px] text-violet-300">Recommended: {a.recommended_investigation}</p>

                {a.analyst_notes?.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-pg-border pt-2 text-[11px]">
                    {a.analyst_notes.map((n: any, idx: number) => (
                      <div key={idx} className="rounded bg-pg-panel p-2">
                        <span className="font-semibold text-pg-text">{n.author}:</span> {n.note}
                      </div>
                    ))}
                  </div>
                )}

                {hasPermission("security:investigate") && (
                  <div className="mt-3 space-y-2 border-t border-pg-border pt-3">
                    <div className="flex gap-2">
                      <input
                        value={noteInputs[a.id] || ""}
                        onChange={(e) => setNoteInputs({ ...noteInputs, [a.id]: e.target.value })}
                        placeholder="Add investigation note..."
                        className="flex-1 rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5 text-xs"
                      />
                      <Button size="sm" variant="secondary" onClick={() => updateAlert(a.id, { note: noteInputs[a.id] })}>
                        <MessageSquarePlus className="h-3.5 w-3.5" /> Add Note
                      </Button>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" variant="secondary" onClick={() => updateAlert(a.id, { investigation_status: "INVESTIGATING" })}>
                        Investigating
                      </Button>
                      <Button size="sm" variant="secondary" onClick={() => updateAlert(a.id, { investigation_status: "FALSE_POSITIVE" })}>
                        Mark False Positive
                      </Button>
                      <Button size="sm" onClick={() => updateAlert(a.id, { investigation_status: "RESOLVED" })}>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Resolve Incident
                      </Button>
                    </div>
                  </div>
                )}
              </Card>
            ))}
          </div>

          <Card>
            <h2 className="mb-3 text-sm font-semibold">Recent Access Event Stream</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-pg-border text-pg-muted">
                  <tr>
                    <th className="py-2 pr-2">Actor</th>
                    <th className="py-2 pr-2">Resource</th>
                    <th className="py-2 pr-2">Action</th>
                    <th className="py-2 pr-2">Rows</th>
                    <th className="py-2">ML Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-pg-border">
                  {events.map((ev) => (
                    <tr key={ev.id}>
                      <td className="py-2 pr-2 font-mono text-[11px]">{ev.actor_identity}</td>
                      <td className="py-2 pr-2 font-mono text-[11px]">{ev.resource_name}</td>
                      <td className="py-2 pr-2">{ev.action} ({ev.outcome})</td>
                      <td className="py-2 pr-2">{ev.records_accessed}</td>
                      <td className="py-2">
                        <Badge variant={ev.anomaly_score >= 0.7 ? "crimson" : ev.anomaly_score >= 0.4 ? "amber" : "emerald"}>
                          {ev.anomaly_score}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
