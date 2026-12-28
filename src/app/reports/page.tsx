"use client";

import React, { useEffect, useState } from "react";
import jsPDF from "jspdf";
import autoTable from "jspdf-autotable";
import { Download, FileBarChart, FileText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch, downloadWithAuth } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

const REPORT_TYPES = [
  { id: "data_inventory", label: "Data Inventory Report" },
  { id: "data_classification", label: "Data Classification Report" },
  { id: "consent_history", label: "Consent History Report" },
  { id: "data_retention", label: "Data Retention Report" },
  { id: "deletion_requests", label: "Deletion Request Report" },
  { id: "access_activity", label: "Access Activity Report" },
  { id: "privacy_risk", label: "Privacy Risk Report" },
  { id: "audit_evidence", label: "Audit Evidence Report" },
];

export default function ReportsPage() {
  const { hasPermission } = useAuth();
  const [selectedType, setSelectedType] = useState("data_inventory");
  const [report, setReport] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch(`/api/reports/generate?report_type=${selectedType}&format=json`)
      .then(setReport)
      .finally(() => setLoading(false));
  }, [selectedType]);

  function exportPdf() {
    if (!report) return;
    const doc = new jsPDF({ orientation: "landscape" });
    doc.setFontSize(14);
    doc.text(`PrivacyGuard — ${report.title}`, 14, 16);
    doc.setFontSize(9);
    doc.text(`Organization: ${report.organization} | Generated: ${report.generated_at}`, 14, 23);
    doc.text(report.compliance_disclaimer, 14, 29);

    const rows = report.rows || [];
    if (rows.length > 0) {
      const headers = Object.keys(rows[0]);
      const body = rows.map((r: any) => headers.map((h) => String(r[h] ?? "")));
      autoTable(doc, {
        head: [headers],
        body,
        startY: 35,
        styles: { fontSize: 8 },
      });
    }
    doc.save(`privacyguard-${report.report_type}.pdf`);
  }

  return (
    <AppShell>
      <PageHeader
        title="Compliance & Reporting Centre"
        description="Live governance reports generated directly from database records for DPDP and GDPR operational evidence."
        actions={
          hasPermission("reports:export") && report && (
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" onClick={() => downloadWithAuth(`/api/reports/generate?report_type=${selectedType}&format=csv`, `privacyguard-${selectedType}.csv`)}>
                <Download className="h-3.5 w-3.5" /> Export CSV
              </Button>
              <Button size="sm" onClick={exportPdf}>
                <FileText className="h-3.5 w-3.5" /> Export PDF
              </Button>
            </div>
          )
        }
      />

      <div className="mb-4 flex flex-wrap gap-2">
        {REPORT_TYPES.map((rt) => (
          <button
            key={rt.id}
            onClick={() => setSelectedType(rt.id)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium ${
              selectedType === rt.id ? "border-violet-500 bg-violet-500/15 text-violet-300" : "border-pg-border bg-pg-surface text-pg-muted"
            }`}
          >
            <FileBarChart className="h-3.5 w-3.5" /> {rt.label}
          </button>
        ))}
      </div>

      {loading || !report ? (
        <LoadingState />
      ) : (
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-pg-border pb-3">
            <div>
              <h2 className="text-sm font-semibold">{report.title}</h2>
              <p className="mt-1 text-[11px] text-pg-muted">{report.compliance_disclaimer}</p>
            </div>
            <Badge variant="violet">{report.total_rows} records</Badge>
          </div>

          {report.rows?.length === 0 ? (
            <p className="py-8 text-center text-xs text-pg-muted">No records available for this report.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-pg-border text-pg-muted">
                  <tr>
                    {Object.keys(report.rows[0]).map((col) => (
                      <th key={col} className="py-2 pr-3 uppercase text-[10px]">{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-pg-border">
                  {report.rows.map((row: any, idx: number) => (
                    <tr key={idx}>
                      {Object.values(row).map((val: any, cidx: number) => (
                        <td key={cidx} className="py-2 pr-3 font-mono text-[11px]">{String(val)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </AppShell>
  );
}
