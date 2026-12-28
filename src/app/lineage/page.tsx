"use client";

import React, { useEffect, useState } from "react";
import { Background, Controls, Edge, Node, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { GitBranch, Plus, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function LineagePage() {
  const { hasPermission } = useAuth();
  const [nodes, setNodes] = useState<Node[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [rawEdges, setRawEdges] = useState<any[]>([]);
  const [selectedInfo, setSelectedInfo] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({
    source_system: "ShopSphere Customer DB",
    destination_system: "Partner Fulfillment API",
    data_fields_transferred: "customer_name, shipping_address",
    processing_purpose: "Courier Dispatch",
    integration_type: "Manual Mapping",
    ownership: "Order Ops",
  });

  async function load() {
    setLoading(true);
    try {
      const data = await apiFetch<any>("/api/lineage");
      const rawNodes = data.nodes || [];
      const flowNodes: Node[] = rawNodes.map((n: any, idx: number) => ({
        id: n.id,
        position: { x: (idx % 3) * 280 + 40, y: Math.floor(idx / 3) * 140 + 40 },
        data: { label: `${n.label} (${n.node_type})` },
        style: {
          background: "#11182b",
          color: "#f1f5f9",
          border: "1px solid #7c3aed",
          borderRadius: 10,
          padding: 10,
          fontSize: 12,
          width: 220,
        },
      }));
      const flowEdges: Edge[] = (data.edges || []).map((e: any) => ({
        id: e.id,
        source: e.source_system,
        target: e.destination_system,
        label: e.integration_type,
        animated: true,
        style: { stroke: "#3b82f6" },
        labelStyle: { fill: "#94a3b8", fontSize: 10 },
      }));
      setNodes(flowNodes);
      setEdges(flowEdges);
      setRawEdges(data.edges || []);
      if (data.edges?.length && !selectedInfo) {
        setSelectedInfo(data.edges[0]);
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function addEdge(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/lineage", {
      method: "POST",
      body: JSON.stringify({
        ...form,
        data_fields_transferred: form.data_fields_transferred.split(",").map((s) => s.trim()).filter(Boolean),
      }),
    });
    await load();
  }

  async function removeEdge(id: string) {
    await apiFetch(`/api/lineage/${id}`, { method: "DELETE" });
    setSelectedInfo(null);
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Data Lineage Explorer"
        description="Interactive graph showing how personal data moves across systems. Relationships are explicitly tagged as Declared or Connector-Observed."
        badge={<Badge variant="blue"><GitBranch className="h-3 w-3" /> Interactive Flow</Badge>}
      />

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2 p-0 overflow-hidden">
            <div className="h-[460px] w-full">
              <ReactFlow
                nodes={nodes}
                edges={edges}
                fitView
                onNodeClick={(_e, node) => {
                  const related = rawEdges.find((re) => re.source_system === node.id || re.destination_system === node.id);
                  if (related) setSelectedInfo(related);
                }}
                onEdgeClick={(_e, edge) => {
                  const match = rawEdges.find((re) => re.id === edge.id);
                  if (match) setSelectedInfo(match);
                }}
              >
                <Background gap={18} color="#1e293b" />
                <Controls />
              </ReactFlow>
            </div>
          </Card>

          <div className="space-y-4">
            <Card>
              <h2 className="mb-2 text-sm font-semibold">Transfer Inspector</h2>
              {selectedInfo ? (
                <div className="space-y-2 text-xs">
                  <div className="font-medium text-violet-400">
                    {selectedInfo.source_system} → {selectedInfo.destination_system}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="blue">{selectedInfo.integration_type}</Badge>
                    <Badge variant="neutral">{selectedInfo.observation_mode}</Badge>
                  </div>
                  <div><span className="text-pg-muted">Purpose:</span> {selectedInfo.processing_purpose}</div>
                  <div><span className="text-pg-muted">Ownership:</span> {selectedInfo.ownership}</div>
                  <div>
                    <span className="text-pg-muted">Fields:</span>{" "}
                    <span className="font-mono text-[11px]">{(selectedInfo.data_fields_transferred || []).join(", ")}</span>
                  </div>
                  <div>
                    <span className="text-pg-muted">Related Policies:</span>{" "}
                    {(selectedInfo.related_policy_names || []).join(", ") || "None"}
                  </div>
                  {hasPermission("lineage:write") && (
                    <Button size="sm" variant="danger" onClick={() => removeEdge(selectedInfo.id)} className="mt-2">
                      <Trash2 className="h-3.5 w-3.5" /> Remove Relationship
                    </Button>
                  )}
                </div>
              ) : (
                <p className="text-xs text-pg-muted">Select a node or edge in the lineage graph to inspect metadata.</p>
              )}
            </Card>

            {hasPermission("lineage:write") && (
              <Card>
                <h2 className="mb-3 text-sm font-semibold">Declare Data Transfer</h2>
                <form onSubmit={addEdge} className="space-y-2.5 text-xs">
                  <input value={form.source_system} onChange={(e) => setForm({ ...form, source_system: e.target.value })} placeholder="Source system" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5" />
                  <input value={form.destination_system} onChange={(e) => setForm({ ...form, destination_system: e.target.value })} placeholder="Destination system" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5" />
                  <input value={form.data_fields_transferred} onChange={(e) => setForm({ ...form, data_fields_transferred: e.target.value })} placeholder="Comma-separated fields" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5 font-mono" />
                  <input value={form.processing_purpose} onChange={(e) => setForm({ ...form, processing_purpose: e.target.value })} placeholder="Processing purpose" className="w-full rounded-lg border border-pg-border bg-pg-panel px-2.5 py-1.5" />
                  <Button type="submit" size="sm" className="w-full"><Plus className="h-3.5 w-3.5" /> Add Lineage Edge</Button>
                </form>
              </Card>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
