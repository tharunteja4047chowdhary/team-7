"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bell, CheckCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, LoadingState, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function NotificationsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const data = await apiFetch<any[]>("/api/notifications");
      setItems(data);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function markRead(id: string) {
    await apiFetch(`/api/notifications/${id}/read`, { method: "POST" });
    await load();
  }

  async function markAll() {
    await apiFetch("/api/notifications/read-all", { method: "POST" });
    await load();
  }

  return (
    <AppShell>
      <PageHeader
        title="Notification Centre"
        description="Alerts for privacy requests, pending approvals, failed deletion tasks, retention expirations, and suspicious access."
        actions={
          <Button size="sm" variant="secondary" onClick={markAll}>
            <CheckCheck className="h-3.5 w-3.5" /> Mark All Read
          </Button>
        }
      />

      {loading ? (
        <LoadingState />
      ) : (
        <div className="space-y-3">
          {items.map((n) => (
            <Card key={n.id} className={n.is_read ? "opacity-70" : "border-violet-500/40"}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-start gap-2.5">
                  <Bell className="mt-0.5 h-4 w-4 text-violet-400" />
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold">{n.title}</span>
                      <Badge variant={n.severity === "CRITICAL" ? "crimson" : n.severity === "WARNING" ? "amber" : "blue"}>
                        {n.severity}
                      </Badge>
                      {!n.is_read && <Badge variant="violet">Unread</Badge>}
                    </div>
                    <p className="mt-1 text-xs text-pg-muted">{n.message}</p>
                    <div className="mt-2 flex items-center gap-3 text-xs">
                      <Link href={n.action_url} className="text-violet-400 hover:underline">
                        Open Module →
                      </Link>
                      {!n.is_read && (
                        <button onClick={() => markRead(n.id)} className="text-pg-muted hover:text-pg-text">
                          Mark read
                        </button>
                      )}
                    </div>
                  </div>
                </div>
                <span className="text-[11px] text-pg-muted">{new Date(n.created_at).toLocaleString()}</span>
              </div>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
