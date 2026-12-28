"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, CheckCircle2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { TrustChart } from "@/components/trust-chart";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { formatDateTime, shortId } from "@/lib/utils";

export default function AgentDetailPage() {
  const { agentId } = useParams<{ agentId: string }>();
  const queryClient = useQueryClient();

  const { data, isLoading, error } = useQuery({
    queryKey: ["agent-detail", agentId],
    queryFn: () => api.agentDetail(agentId),
    refetchInterval: 5000,
  });

  if (isLoading) {
    return <div className="text-xs text-muted-foreground">Loading agent profile…</div>;
  }
  if (error || !data) {
    return <div className="text-xs text-status-red">Failed to load agent: {String(error)}</div>;
  }

  const isSuspended = data.trust.status === "suspended";

  const handleToggleSuspend = async () => {
    try {
      if (isSuspended) {
        await api.resumeAgent(agentId);
        toast.success(`${data.card.name} resumed.`);
      } else {
        await api.suspendAgent(agentId);
        toast.warning(`${data.card.name} suspended.`);
      }
      queryClient.invalidateQueries({ queryKey: ["agent-detail", agentId] });
      queryClient.invalidateQueries({ queryKey: ["agents"] });
    } catch (err) {
      toast.error(`Action failed: ${String(err)}`);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            href="/agents"
            className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3 w-3" /> Back to roster
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-foreground">
              {data.card.name}
            </h1>
            <StatusBadge status={data.trust.status} />
            {data.trust.suspect_ring && <Badge variant="amber">suspect ring</Badge>}
            <Badge variant="verified">
              <ShieldCheck className="h-3 w-3" /> Card signed
            </Badge>
          </div>
          <div className="font-mono text-[11px] text-muted-foreground">
            {data.card.agent_id} · owner={data.card.owner}
          </div>
        </div>

        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant={isSuspended ? "success" : "destructive"} size="sm">
              {isSuspended ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Resume Agent
                </>
              ) : (
                <>
                  <Ban className="h-3.5 w-3.5" /> Suspend Agent
                </>
              )}
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {isSuspended ? `Resume ${data.card.name}?` : `Suspend ${data.card.name}?`}
              </AlertDialogTitle>
              <AlertDialogDescription>
                {isSuspended
                  ? "This signs a RESUME action into the audit ledger and restores discovery eligibility based on its current trust score."
                  : "This signs a SUSPEND action into the audit ledger. The Registry will immediately block all messages to/from this agent."}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction onClick={handleToggleSuspend}>
                {isSuspended ? "Confirm Resume" : "Confirm Suspend"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>

      {/* Trust stats + Recharts History */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-border bg-surface p-4 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold text-foreground">Trust Score History</h2>
            <span className="font-mono text-[11px] text-muted-foreground">
              α={data.trust.alpha.toFixed(2)} · β={data.trust.beta.toFixed(2)} · score=
              <strong className="text-foreground"> {data.trust.score.toFixed(4)}</strong>
            </span>
          </div>
          <TrustChart history={data.trust_history} />
        </div>

        <div className="rounded-xl border border-border bg-surface p-4">
          <h2 className="mb-3 text-xs font-semibold text-foreground">Signed Agent Card</h2>
          <dl className="space-y-2 text-[11px]">
            <div>
              <dt className="text-muted-foreground">Endpoint</dt>
              <dd className="font-mono text-foreground">{data.card.endpoint}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Permissions</dt>
              <dd className="mt-1 flex flex-wrap gap-1">
                {data.card.permissions.map((p) => (
                  <Badge key={p} className="font-mono text-[10px]">
                    {p}
                  </Badge>
                ))}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Public Key (Ed25519)</dt>
              <dd className="break-all font-mono text-[10px] text-muted-foreground">
                {data.card.public_key}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Card Signature</dt>
              <dd className="break-all font-mono text-[10px] text-muted-foreground">
                {data.card.signature}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Task History */}
      <div className="rounded-xl border border-border bg-surface p-4">
        <h2 className="mb-3 text-xs font-semibold text-foreground">Recent Task History</h2>
        {data.tasks.length === 0 ? (
          <div className="text-xs text-muted-foreground">No tasks involving this agent yet.</div>
        ) : (
          <div className="divide-y divide-border">
            {data.tasks.map((t) => (
              <div
                key={t.task_id}
                className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs"
              >
                <div className="flex items-center gap-3">
                  <Link
                    href={`/tasks/${t.task_id}`}
                    className="font-mono text-[11px] text-accent-cyan hover:underline"
                  >
                    {shortId(t.task_id, 12)}
                  </Link>
                  <span className="font-mono text-[11px] text-muted-foreground">{t.skill_id}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {formatDateTime(t.created_at)}
                  </span>
                  <Badge variant={t.status === "completed" ? "green" : "amber"}>{t.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
