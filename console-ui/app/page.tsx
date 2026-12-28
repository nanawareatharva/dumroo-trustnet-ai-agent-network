"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { ArrowRight, CheckCircle2, Loader2, Play, ShieldCheck, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useEventStream } from "@/hooks/use-event-stream";
import { StatCounter } from "@/components/stat-counter";
import { NetworkGraph } from "@/components/network-graph/network-graph";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatTime, shortId } from "@/lib/utils";

export default function OverviewPage() {
  const queryClient = useQueryClient();
  const { events: wsEvents, chainValid } = useEventStream();
  const [topic, setTopic] = useState("agent-identity");
  const [runningPipeline, setRunningPipeline] = useState(false);

  const handleRunPipeline = async () => {
    setRunningPipeline(true);
    try {
      await api.runPipeline(topic);
      toast.success(`Started 3-agent pipeline for "${topic}" — watch the graph!`);
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["overview"] });
        queryClient.invalidateQueries({ queryKey: ["tasks"] });
      }, 1500);
    } catch (err) {
      toast.error(`Pipeline failed: ${String(err)}`);
    } finally {
      setTimeout(() => setRunningPipeline(false), 800);
    }
  };

  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
    refetchInterval: 4000,
  });
  const { data: agentsResp } = useQuery({
    queryKey: ["agents"],
    queryFn: api.agents,
    refetchInterval: 4000,
  });
  const { data: logResp } = useQuery({
    queryKey: ["log-recent"],
    queryFn: () => api.log({ limit: 25 }),
    refetchInterval: 5000,
  });
  const { data: tasksResp } = useQuery({
    queryKey: ["tasks"],
    queryFn: api.tasks,
    refetchInterval: 5000,
  });

  const agents = agentsResp?.agents ?? [];
  const mergedEvents =
    wsEvents.length > 0 ? wsEvents.slice(0, 12) : [...(logResp?.events ?? [])].reverse().slice(0, 12);
  const recentTasks = (tasksResp?.tasks ?? []).slice(0, 6);

  return (
    <div className="space-y-5">
      {!overview && (
        <div className="rounded-xl border border-status-amber/40 bg-status-amber/10 px-4 py-3 text-xs text-status-amber">
          Cannot reach the FastAPI Registry at <span className="font-mono">http://127.0.0.1:8000</span>.
          Start it by running <span className="font-mono">start.bat</span> (or{" "}
          <span className="font-mono">.\.venv\Scripts\python.exe run_demo.py --serve</span>) in a terminal.
        </div>
      )}
      {/* Hero Overview Stat Row (§4.2) */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCounter
          label="Active Agents"
          value={overview?.active_agents ?? 0}
          suffix={`/ ${overview?.total_agents ?? 0}`}
          hint="active + probation tiers"
          highlight
        />
        <StatCounter
          label="Tasks Completed"
          value={overview?.tasks_completed ?? 0}
          hint="cryptographically logged"
        />
        <StatCounter
          label="Attacks Survived"
          value={overview?.attacks_survived ?? 0}
          suffix="/ 3"
          hint={
            overview?.survived_list?.length
              ? overview.survived_list.join(" · ")
              : "run attacks on /attacks"
          }
          highlight
        />
        <StatCounter
          label="Network Trust Avg"
          value={overview?.network_trust_avg ?? 0.5}
          decimals={3}
          hint={!overview ? "backend offline" : chainValid ? "audit chain VALID" : "audit chain TAMPERED"}
        />
      </div>

      {/* Main Network Graph + Live Feed Split */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <NetworkGraph agents={agents} recentEvents={logResp?.events ?? []} />
        </div>

        <div className="flex h-[470px] flex-col rounded-xl border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-accent-cyan" />
              <h2 className="text-xs font-semibold text-foreground">Live Signal Feed</h2>
            </div>
            <Link href="/log" className="text-[11px] text-muted-foreground hover:text-foreground">
              View all →
            </Link>
          </div>
          <div className="flex-1 divide-y divide-border overflow-y-auto px-3 py-1">
            {mergedEvents.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
                Waiting for agent activity…
              </div>
            ) : (
              mergedEvents.map((ev) => {
                const isBad =
                  ev.event_type === "SIGNATURE_INVALID" || ev.event_type === "REPLAY_REJECTED";
                const taskId = ev.payload?.task_id;
                return (
                  <motion.div
                    key={ev.seq}
                    initial={{ opacity: 0, y: -6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.25 }}
                    className="py-2.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        {isBad ? (
                          <XCircle className="h-3.5 w-3.5 text-status-red" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5 text-status-green" />
                        )}
                        <span className="font-mono font-medium text-foreground">
                          {ev.event_type}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] text-muted-foreground">
                        {formatTime(ev.timestamp)}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2 pl-5">
                      <span className="truncate font-mono text-[10px] text-muted-foreground">
                        #{ev.seq} · {shortId(ev.hash, 10)}
                      </span>
                      {taskId && (
                        <Link
                          href={`/tasks/${String(taskId)}`}
                          className="font-mono text-[10px] text-accent-cyan hover:underline"
                        >
                          trace →
                        </Link>
                      )}
                    </div>
                  </motion.div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Recent Tasks + Live Pipeline Trigger */}
      <div className="rounded-xl border border-border bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold text-foreground">Recent Verified Tasks</h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              aria-label="Pipeline topic"
              className="h-7 rounded-md border border-border bg-background px-2 font-mono text-[11px] text-foreground focus:border-accent-violet focus:outline-none"
            >
              <option value="agent-identity">topic: agent-identity</option>
              <option value="zero-trust-mesh">topic: zero-trust-mesh</option>
            </select>
            <Button onClick={handleRunPipeline} disabled={runningPipeline} size="sm">
              {runningPipeline ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Running…
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" /> Run Pipeline
                </>
              )}
            </Button>
            <Button asChild variant="secondary" size="sm">
              <Link href="/attacks">
                Open Attack Console <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </div>
        </div>
        {recentTasks.length === 0 ? (
          <div className="text-xs text-muted-foreground">No tasks yet.</div>
        ) : (
          <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
            {recentTasks.map((t) => (
              <Link
                key={t.task_id}
                href={`/tasks/${t.task_id}`}
                className="group rounded-lg border border-border bg-background/60 p-3 transition-colors hover:border-accent-violet/50"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-medium text-foreground">
                    {shortId(t.task_id, 10)}
                  </span>
                  <Badge variant={t.rating_outcome === "failure" ? "red" : "green"}>
                    {t.rating_outcome ?? t.status}
                  </Badge>
                </div>
                <div className="mt-1.5 text-[11px] text-muted-foreground">
                  {t.requester_name} → <span className="text-foreground">{t.worker_name}</span>
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                  {t.skill_id}
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
