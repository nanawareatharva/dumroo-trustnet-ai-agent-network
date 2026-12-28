"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Loader2, Play, ShieldAlert, ShieldCheck } from "lucide-react";
import type { AttackResult } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge, StatusBadge } from "@/components/ui/badge";

type AttackCardProps = {
  id: "impersonation" | "fake_reviews" | "bad_work";
  title: string;
  description: string;
  defense: string;
  result?: AttackResult;
  onRun: () => void;
  running: boolean;
};

export function AttackCard({
  title,
  description,
  defense,
  result,
  onRun,
  running,
}: AttackCardProps) {
  const isBusy = running || result?.state === "running";
  const chartData = (result?.changes ?? []).slice(0, 6).map((c) => ({
    name: c.name.length > 14 ? c.name.slice(0, 14) : c.name,
    before: Number(c.before.toFixed(3)),
    after: Number(c.after.toFixed(3)),
  }));

  return (
    <div className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-border bg-surface p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-status-red" />
            <h3 className="text-sm font-semibold text-foreground">{title}</h3>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{description}</p>
        </div>
        {result?.state === "completed" && (
          <Badge variant="green">
            <ShieldCheck className="h-3 w-3" />
            survived
          </Badge>
        )}
        {result?.state === "failed" && <Badge variant="red">error</Badge>}
        {isBusy && <Badge variant="amber">running</Badge>}
      </div>

      <div className="mt-3 rounded-lg border border-border bg-background/60 px-3 py-2 text-[11px] text-muted-foreground">
        <span className="font-medium text-foreground">Expected defense:</span> {defense}
      </div>

      <div className="mt-4">
        <Button onClick={onRun} disabled={isBusy} size="sm" className="w-full">
          {isBusy ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Running attack…
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Run Attack
            </>
          )}
        </Button>
      </div>

      {result && result.state !== "running" && (
        <div className="mt-4 flex flex-1 flex-col gap-3 border-t border-border pt-4">
          {chartData.length > 0 && (
            <div>
              <div className="mb-1.5 text-[11px] font-medium text-muted-foreground">
                Before vs. After Trust Score
              </div>
              <div className="h-40 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(144,144,166,0.12)" />
                    <XAxis dataKey="name" tick={{ fill: "#9090a6", fontSize: 9 }} />
                    <YAxis domain={[0, 1]} tick={{ fill: "#9090a6", fontSize: 9 }} />
                    <Tooltip
                      contentStyle={{
                        background: "#171722",
                        border: "1px solid #232333",
                        borderRadius: "8px",
                        fontSize: "11px",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "10px" }} />
                    <Bar dataKey="before" fill="#64748B" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="after" fill="#06B6D4" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {result.changes.length > 0 && (
            <div className="space-y-1.5">
              {result.changes.slice(0, 5).map((c) => (
                <div
                  key={c.agent_id}
                  className="flex items-center justify-between rounded-md border border-border bg-background/50 px-2.5 py-1.5 text-[11px]"
                >
                  <span className="font-medium text-foreground">{c.name}</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-muted-foreground">
                      {c.before.toFixed(3)} → {c.after.toFixed(3)}
                    </span>
                    <StatusBadge status={c.status} />
                    {c.suspect_ring && <Badge variant="amber">ring</Badge>}
                  </div>
                </div>
              ))}
            </div>
          )}

          <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border bg-background p-2.5 font-mono text-[10px] leading-relaxed text-muted-foreground">
            {result.stdout || result.stderr || "No output captured."}
          </pre>
        </div>
      )}
    </div>
  );
}
