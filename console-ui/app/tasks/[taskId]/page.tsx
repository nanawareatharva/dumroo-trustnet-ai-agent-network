"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { TaskStepper } from "@/components/task-stepper";
import { Badge } from "@/components/ui/badge";

export default function TaskTracePage() {
  const { taskId } = useParams<{ taskId: string }>();

  const { data, isLoading, error } = useQuery({
    queryKey: ["task-trace", taskId],
    queryFn: () => api.taskTrace(taskId),
    refetchInterval: 4000,
  });

  if (isLoading) {
    return <div className="text-xs text-muted-foreground">Loading task trace…</div>;
  }
  if (error || !data) {
    return <div className="text-xs text-status-red">Failed to load task trace: {String(error)}</div>;
  }

  const anyFailed = data.steps.some((s) => !s.verified);

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <Link
          href="/log"
          className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3 w-3" /> Back to event log
        </Link>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-lg font-semibold tracking-tight text-foreground">
            Task &ldquo;Why&rdquo; Trace
          </h1>
          <Badge variant={anyFailed ? "red" : "green"}>
            {anyFailed ? "Contains rejected step" : "All signatures verified"}
          </Badge>
        </div>
        <div className="font-mono text-[11px] text-muted-foreground">task_id: {data.task_id}</div>
      </div>

      <TaskStepper trace={data} />
    </div>
  );
}
