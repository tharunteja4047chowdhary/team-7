"use client";

import React, { useEffect, useState } from "react";
import { Download, Edit3, History, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch, downloadWithAuth } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

const CATEGORIES = ["ALL", "Email", "Phone", "Name", "Customer ID", "Address", "IP Address", "Financial", "Order Reference"];
const SENSITIVITIES = ["ALL", "Public", "Internal", "Confidential", "Restricted"];

export default function InventoryPage() {
  const { hasPermission } = useAuth();
  const [assets, setAssets] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("ALL");
  const [sensitivity, setSensitivity] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<any>(null);
  const [historyAsset, setHistoryAsset] = useState<any>(null);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      if (category !== "ALL") params.set("category", category);
      if (sensitivity !== "ALL") params.set("sensitivity", sensitivity);
      const data = await apiFetch<any[]>(`/api/inventory/assets?${params.toString()}`);
      setAssets(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [category, sensitivity]);

  async function saveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    try {
      await apiFetch(`/api/inventory/assets/${editing.id}`, {
        method: "PUT",
        body: JSON.stringify({
          data_category: editing.data_category,
          sensitivity_classification: editing.sensitivity_classification,
          processing_purpose: editing.processing_purpose,
          data_owner: editing.data_owner,
          retention_policy_name: editing.retention_policy_name,
          legal_basis: editing.legal_basis,
        }),
      });
      setEditing(null);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  }

  const sensVariant = (s: string) =>
    s === "Restricted" ? "crimson" : s === "Confidential" ? "violet" : s === "Internal" ? "blue" : "emerald";

  return (
    <AppShell>
      <PageHeader
        title="Data Inventory & Classification"
        description="Centralized catalog of discovered personal data assets, ownership, legal basis, and masked sample previews."
        actions={
          hasPermission("inventory:export") && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => downloadWithAuth("/api/inventory/export", "privacyguard-data-inventory.csv")}
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </Button>
          )
        }
      />

      {error && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}

      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-pg-muted" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search asset, field, table, or system..."
              className="w-full rounded-lg border border-pg-border bg-pg-panel py-1.5 pl-8 pr-3 text-xs text-pg-text"
            />
          </div>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-1.5 text-xs">
            {CATEGORIES.map((c) => <option key={c} value={c}>Category: {c}</option>)}
          </select>
          <select value={sensitivity} onChange={(e) => setSensitivity(e.target.value)} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-1.5 text-xs">
            {SENSITIVITIES.map((s) => <option key={s} value={s}>Sensitivity: {s}</option>)}
          </select>
          <Button size="sm" variant="secondary" onClick={load}>Search</Button>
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
                  <th className="py-2.5 pr-3">ID</th>
                  <th className="py-2.5 pr-3">Asset / Field</th>
                  <th className="py-2.5 pr-3">Source & Table</th>
                  <th className="py-2.5 pr-3">Category</th>
                  <th className="py-2.5 pr-3">Sensitivity</th>
                  <th className="py-2.5 pr-3">Purpose & Basis</th>
                  <th className="py-2.5 pr-3">Owner</th>
                  <th className="py-2.5 pr-3">Masked Sample</th>
                  <th className="py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-pg-border">
                {assets.map((a) => (
                  <tr key={a.id} className="hover:bg-pg-panel/50">
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-pg-muted">{a.asset_code}</td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-pg-text">{a.asset_name}</div>
                      <div className="font-mono text-[11px] text-pg-muted">{a.field_name}</div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div>{a.source_system}</div>
                      <div className="font-mono text-[11px] text-pg-muted">{a.table_name}</div>
                    </td>
                    <td className="py-2.5 pr-3"><Badge variant="neutral">{a.data_category}</Badge></td>
                    <td className="py-2.5 pr-3"><Badge variant={sensVariant(a.sensitivity_classification)}>{a.sensitivity_classification}</Badge></td>
                    <td className="py-2.5 pr-3">
                      <div>{a.processing_purpose}</div>
                      <div className="text-[11px] text-pg-muted">{a.legal_basis} · {a.retention_policy_name}</div>
                    </td>
                    <td className="py-2.5 pr-3">{a.data_owner}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-pg-muted">{a.masked_sample}</td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        <button onClick={() => setHistoryAsset(a)} className="rounded border border-pg-border p-1 text-pg-muted hover:text-pg-text" title="History">
                          <History className="h-3.5 w-3.5" />
                        </button>
                        {hasPermission("inventory:write") && (
                          <button onClick={() => setEditing({ ...a })} className="rounded border border-pg-border p-1 text-pg-muted hover:text-violet-400" title="Edit Classification">
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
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

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-lg">
            <h3 className="mb-3 text-sm font-semibold">Edit Classification: {editing.asset_code}</h3>
            <form onSubmit={saveEdit} className="space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-pg-muted">Category</label>
                  <select value={editing.data_category} onChange={(e) => setEditing({ ...editing, data_category: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                    {CATEGORIES.filter((c) => c !== "ALL").map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-pg-muted">Sensitivity</label>
                  <select value={editing.sensitivity_classification} onChange={(e) => setEditing({ ...editing, sensitivity_classification: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                    {SENSITIVITIES.filter((s) => s !== "ALL").map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1 block text-pg-muted">Processing Purpose</label>
                <input value={editing.processing_purpose} onChange={(e) => setEditing({ ...editing, processing_purpose: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-pg-muted">Data Owner</label>
                  <input value={editing.data_owner} onChange={(e) => setEditing({ ...editing, data_owner: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2" />
                </div>
                <div>
                  <label className="mb-1 block text-pg-muted">Legal Basis</label>
                  <select value={editing.legal_basis} onChange={(e) => setEditing({ ...editing, legal_basis: e.target.value })} className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-2">
                    {["Contract", "Consent", "Legal Obligation", "Legitimate Interest"].map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="secondary" size="sm" onClick={() => setEditing(null)}>Cancel</Button>
                <Button type="submit" size="sm">Save Classification</Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {historyAsset && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-lg">
            <h3 className="mb-3 text-sm font-semibold">Asset History: {historyAsset.asset_name}</h3>
            <div className="max-h-72 space-y-2 overflow-y-auto text-xs">
              {(historyAsset.history || []).map((h: any, i: number) => (
                <div key={i} className="rounded-lg border border-pg-border bg-pg-panel p-2.5">
                  <div className="font-semibold">{h.event}</div>
                  <div className="text-pg-muted">{h.timestamp} · {h.actor}</div>
                  {h.rationale && <div className="mt-1 text-pg-text">{h.rationale}</div>}
                </div>
              ))}
            </div>
            <div className="mt-4 flex justify-end">
              <Button size="sm" variant="secondary" onClick={() => setHistoryAsset(null)}>Close</Button>
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
