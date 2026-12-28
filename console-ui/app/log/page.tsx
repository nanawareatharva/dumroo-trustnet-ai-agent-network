"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Download, Search, ShieldCheck, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useEventStream } from "@/hooks/use-event-stream";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateTime, shortId } from "@/lib/utils";

const EVENT_TYPES = [
  "all",
  "AGENT_REGISTERED",
  "DISCOVERY_QUERY",
  "MESSAGE_RELAYED",
  "TRUST_UPDATED",
  "SIGNATURE_INVALID",
  "REPLAY_REJECTED",
  "CONSOLE_ACTION",
  "ATTACK_STARTED",
  "ATTACK_COMPLETED",
];

export default function EventLogPage() {
  const { eventCount } = useEventStream();
  const [typeFilter, setTypeFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  const { data } = useQuery({
    queryKey: ["log-full", typeFilter, searchQuery, eventCount],
    queryFn: () =>
      api.log({
        type: typeFilter,
        q: searchQuery || undefined,
        limit: 500,
      }),
    refetchInterval: 4000,
  });

  const events = useMemo(() => [...(data?.events ?? [])].reverse(), [data]);

  const handleExport = () => {
    const blob = new Blob([JSON.stringify(events, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "dumroo-audit-log.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-foreground">
            Hash-Chained Audit Event Log
          </h1>
          <p className="text-xs text-muted-foreground">
            Every signed envelope, verification rejection, trust update, and human override.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Badge variant={data?.chain_valid !== false ? "verified" : "red"}>
            <ShieldCheck className="h-3 w-3" />
            {data?.chain_valid !== false ? "Chain VALID" : "Chain TAMPERED"} ({data?.total ?? 0})
          </Badge>
          <Button variant="secondary" size="sm" onClick={handleExport}>
            <Download className="h-3.5 w-3.5" /> Export JSON
          </Button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-border bg-surface p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-foreground" />
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search agent ID, task ID, message, or event type…"
            className="h-8 w-full rounded-md border border-border bg-background pl-8 pr-3 text-xs text-foreground placeholder:text-muted-foreground focus:border-accent-violet focus:outline-none"
          />
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="h-8 rounded-md border border-border bg-background px-2.5 font-mono text-xs text-foreground focus:border-accent-violet focus:outline-none"
        >
          {EVENT_TYPES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-xl border border-border bg-surface">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-surface-elevated text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="px-3 py-2.5">Seq</th>
                <th className="px-3 py-2.5">Event</th>
                <th className="px-3 py-2.5">Timestamp</th>
                <th className="px-3 py-2.5">Hash</th>
                <th className="px-3 py-2.5">Details</th>
                <th className="px-3 py-2.5">Trace</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {events.map((ev) => {
                const isBad =
                  ev.event_type === "SIGNATURE_INVALID" || ev.event_type === "REPLAY_REJECTED";
                const taskId = ev.payload?.task_id;
                const summaryPayload = { ...ev.payload };
                delete summaryPayload.envelope;
                return (
                  <tr key={ev.seq} className="hover:bg-muted/40">
                    <td className="px-3 py-2 font-mono text-[11px] text-muted-foreground">
                      #{ev.seq}
                    </td>
                    <td className="px-3 py-2">
                      <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-medium">
                        {isBad ? (
                          <XCircle className="h-3.5 w-3.5 text-status-red" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5 text-status-green" />
                        )}
                        {ev.event_type}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-muted-foreground">
                      {formatDateTime(ev.timestamp)}
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px] text-muted-foreground">
                      {shortId(ev.hash, 12)}
                    </td>
                    <td className="max-w-[260px] truncate px-3 py-2 font-mono text-[10px] text-muted-foreground">
                      {JSON.stringify(summaryPayload)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">
                      {taskId ? (
                        <Link
                          href={`/tasks/${String(taskId)}`}
                          className="font-mono text-[11px] text-accent-cyan hover:underline"
                        >
                          trace →
                        </Link>
                      ) : (
                        <span className="text-[10px] text-muted-foreground">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
