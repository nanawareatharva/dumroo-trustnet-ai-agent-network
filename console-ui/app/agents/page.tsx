"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpDown } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { shortId } from "@/lib/utils";

type SortKey = "trust_score" | "tasks_completed" | "name" | "status";

export default function AgentsPage() {
  const { data } = useQuery({
    queryKey: ["agents"],
    queryFn: api.agents,
    refetchInterval: 4000,
  });

  const [sortKey, setSortKey] = useState<SortKey>("trust_score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const agents = useMemo(() => {
    const list = [...(data?.agents ?? [])];
    list.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      const cmp =
        typeof av === "number" && typeof bv === "number"
          ? av - bv
          : String(av).localeCompare(String(bv));
      return sortDir === "asc" ? cmp : -cmp;
    });
    return list;
  }, [data, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "name" ? "asc" : "desc");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-foreground">Agent Roster</h1>
          <p className="text-xs text-muted-foreground">
            Registered Ed25519 Agent Cards ranked by Sybil-resistant Beta reputation.
          </p>
        </div>
        <span className="font-mono text-xs text-muted-foreground">{agents.length} total</span>
      </div>

      <div className="overflow-hidden rounded-xl border border-border bg-surface">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-surface-elevated text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5">
                  <button
                    onClick={() => toggleSort("name")}
                    className="inline-flex items-center gap-1 hover:text-foreground cursor-pointer"
                  >
                    Agent <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5">Agent ID</th>
                <th className="px-4 py-2.5">Owner</th>
                <th className="px-4 py-2.5">Skills</th>
                <th className="px-4 py-2.5">
                  <button
                    onClick={() => toggleSort("trust_score")}
                    className="inline-flex items-center gap-1 hover:text-foreground cursor-pointer"
                  >
                    Trust <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5">
                  <button
                    onClick={() => toggleSort("tasks_completed")}
                    className="inline-flex items-center gap-1 hover:text-foreground cursor-pointer"
                  >
                    Tasks <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5">
                  <button
                    onClick={() => toggleSort("status")}
                    className="inline-flex items-center gap-1 hover:text-foreground cursor-pointer"
                  >
                    Status <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {agents.map((a) => (
                <tr key={a.agent_id} className="transition-colors hover:bg-muted/40">
                  <td className="px-4 py-2.5 font-medium text-foreground">
                    <Link href={`/agents/${a.agent_id}`} className="hover:underline">
                      {a.name}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground">
                    {shortId(a.agent_id, 12)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground">
                    {a.owner}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {a.skills.length > 0 ? (
                        a.skills.map((s) => (
                          <Badge key={s.id} className="font-mono text-[10px]">
                            {s.id}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-[11px] text-muted-foreground">coordinator</span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-muted">
                        <div
                          className="accent-gradient h-full transition-all duration-300"
                          style={{ width: `${Math.round(a.trust_score * 100)}%` }}
                        />
                      </div>
                      <span className="font-mono font-medium tabular-nums">
                        {a.trust_score.toFixed(4)}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-2.5 font-mono tabular-nums text-muted-foreground">
                    {a.tasks_completed}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-1.5">
                      <StatusBadge status={a.status} />
                      {a.suspect_ring && <Badge variant="amber">suspect ring</Badge>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
