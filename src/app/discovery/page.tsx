"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Play, Search, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function DiscoveryPage() {
  const { hasPermission } = useAuth();
  const [sources, setSources] = useState<any[]>([]);
  const [scans, setScans] = useState<any[]>([]);
  const [selectedSource, setSelectedSource] = useState("");
  const [uploadName, setUploadName] = useState("ShopSphere Partner CSV");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const [s, sc] = await Promise.all([
        apiFetch<any[]>("/api/integrations"),
        apiFetch<any[]>("/api/discovery/scans"),
      ]);
      setSources(s);
      if (s.length && !selectedSource) setSelectedSource(s[0].id);
      setScans(sc);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function runAuthorizedScan() {
    if (!selectedSource) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await apiFetch<any>("/api/discovery/scan", {
        method: "POST",
        body: JSON.stringify({ data_source_id: selectedSource }),
      });
      setMessage(`Scan completed (${res.engine_used}): ${res.fields_discovered} personal data fields discovered with masked samples.`);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadScan(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("source_name", uploadName);
      const res = await apiFetch<any>("/api/discovery/upload", {
        method: "POST",
        body: fd,
      });
      setMessage(`Uploaded & scanned '${res.source_name}': ${res.fields_discovered} fields classified.`);
      setFile(null);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function approveScan(scanId: string) {
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<any>(`/api/discovery/scans/${scanId}/approve`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMessage(`Approved discovery results into Data Inventory (${res.assets_added} new assets added).`);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Personal Data Discovery Engine"
        description="Discover and classify personal information across authorized connectors, CSVs, and JSON datasets with masked samples."
        badge={<Badge variant="violet">Regex + Rules + Presidio</Badge>}
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}
      {message && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-400">{message}</div>}

      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center gap-2">
            <Search className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold">Scan Authorized Connected System</h2>
          </div>
          <p className="mb-3 text-xs text-pg-muted">
            Only systems with explicit scan authorization and approved schema allowlists can be scanned. Raw PII is masked prior to storage in findings.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <select
              value={selectedSource}
              onChange={(e) => setSelectedSource(e.target.value)}
              className="flex-1 rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-xs text-pg-text"
            >
              {sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.connector_type}) — {s.scan_authorized ? "Authorized" : "Authorization Required"}
                </option>
              ))}
            </select>
            {hasPermission("discovery:scan") && (
              <Button onClick={runAuthorizedScan} disabled={busy || !selectedSource}>
                <Play className="h-3.5 w-3.5" /> Run Authorized Scan
              </Button>
            )}
          </div>
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2">
            <Upload className="h-4 w-4 text-blue-400" />
            <h2 className="text-sm font-semibold">Upload CSV / JSON Dataset for Classification</h2>
          </div>
          <form onSubmit={uploadScan} className="flex flex-col gap-3">
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                value={uploadName}
                onChange={(e) => setUploadName(e.target.value)}
                placeholder="Dataset source name"
                className="rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-xs text-pg-text"
              />
              <input
                type="file"
                accept=".csv,.json"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5 text-xs text-pg-muted"
              />
            </div>
            {hasPermission("discovery:scan") && (
              <Button type="submit" variant="secondary" disabled={busy || !file}>
                <Upload className="h-3.5 w-3.5" /> Scan Uploaded File
              </Button>
            )}
          </form>
        </Card>
      </div>

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-4">
          {scans.map((scan) => (
            <Card key={scan.id}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-semibold">{scan.source_name}</h3>
                    <Badge variant={scan.approved_for_inventory ? "emerald" : "amber"}>
                      {scan.approved_for_inventory ? "Approved in Inventory" : "Pending Approval"}
                    </Badge>
                    <Badge variant="blue">{scan.engine_used}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-pg-muted">
                    Schemas: {(scan.schemas_scanned || []).join(", ") || "N/A"} · Tables: {scan.tables_scanned} · Fields Discovered: {scan.fields_discovered}
                  </p>
                </div>
                {!scan.approved_for_inventory && hasPermission("discovery:approve") && (
                  <Button size="sm" onClick={() => approveScan(scan.id)} disabled={busy}>
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve Results to Inventory
                  </Button>
                )}
              </div>

              {scan.errors?.length > 0 && (
                <div className="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-300">
                  Scan warnings: {scan.errors.join(" | ")}
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-pg-border text-pg-muted">
                    <tr>
                      <th className="py-2 pr-3">Table</th>
                      <th className="py-2 pr-3">Field</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Sensitivity</th>
                      <th className="py-2 pr-3">Confidence</th>
                      <th className="py-2 pr-3">Masked Sample</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-pg-border">
                    {(scan.findings || []).map((f: any, idx: number) => (
                      <tr key={idx}>
                        <td className="py-2 pr-3 font-mono text-[11px]">{f.table_name}</td>
                        <td className="py-2 pr-3 font-mono text-[11px] font-medium">{f.field_name}</td>
                        <td className="py-2 pr-3"><Badge variant="violet">{f.data_category}</Badge></td>
                        <td className="py-2 pr-3">{f.sensitivity_classification}</td>
                        <td className="py-2 pr-3">{Math.round((f.confidence_score || 0) * 100)}%</td>
                        <td className="py-2 pr-3 font-mono text-[11px] text-pg-muted">{f.masked_sample}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
