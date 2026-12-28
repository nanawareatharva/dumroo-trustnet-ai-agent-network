"use client";

import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { motion } from "motion/react";
import type { AgentStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

export type AgentNodeData = {
  agent_id: string;
  name: string;
  trust_score: number;
  status: AgentStatus;
  suspect_ring: boolean;
  skillLabel: string;
};

export type AgentFlowNode = Node<AgentNodeData, "agent">;

function lerpColor(t: number): string {
  // Low trust -> desaturated grey (#454558), high trust -> violet (#7C3AED) / cyan (#06B6D4)
  const clamped = Math.max(0, Math.min(1, t));
  const r = Math.round(69 + (124 - 69) * clamped);
  const g = Math.round(69 + (58 - 69) * clamped);
  const b = Math.round(88 + (237 - 88) * clamped);
  const r2 = Math.round(69 + (6 - 69) * clamped);
  const g2 = Math.round(69 + (182 - 69) * clamped);
  const b2 = Math.round(88 + (212 - 88) * clamped);
  return `linear-gradient(135deg, rgb(${r},${g},${b}) 0%, rgb(${r2},${g2},${b2}) 100%)`;
}

export function AgentNode({ data }: NodeProps<AgentFlowNode>) {
  const diameter = Math.round(66 + data.trust_score * 30);
  const isQuarantined = data.status === "quarantined";
  const isSuspended = data.status === "suspended";

  return (
    <motion.div
      initial={{ scale: 0.9, opacity: 0 }}
      animate={
        isQuarantined
          ? { scale: 1, opacity: 1, x: [0, -3, 3, -2, 2, 0] }
          : { scale: 1, opacity: 1, x: 0 }
      }
      transition={
        isQuarantined
          ? { duration: 0.45, ease: "easeOut" }
          : { duration: 0.35, ease: "easeOut" }
      }
      className="group relative flex flex-col items-center cursor-pointer"
    >
      <Handle type="target" position={Position.Top} className="!opacity-0" />
      <Handle type="source" position={Position.Bottom} className="!opacity-0" />

      <div
        style={{
          width: diameter,
          height: diameter,
          backgroundImage: isSuspended
            ? "none"
            : isQuarantined
            ? "linear-gradient(135deg, rgba(239,68,68,0.28), rgba(239,68,68,0.12))"
            : lerpColor(data.trust_score),
        }}
        className={cn(
          "flex flex-col items-center justify-center rounded-full p-[2px] transition-transform group-hover:scale-105",
          isQuarantined && "ring-2 ring-status-red ring-offset-2 ring-offset-background",
          isSuspended && "border-2 border-dashed border-status-slate bg-surface",
          !isQuarantined && !isSuspended && data.suspect_ring && "ring-2 ring-status-amber ring-offset-2 ring-offset-background"
        )}
      >
        <div className="flex h-full w-full flex-col items-center justify-center rounded-full bg-surface/90 text-center">
          <span className="font-mono text-xs font-semibold tabular-nums text-foreground">
            {data.trust_score.toFixed(2)}
          </span>
          <span className="text-[9px] uppercase tracking-wider text-muted-foreground">
            {data.status === "quarantined"
              ? "quar"
              : data.status === "suspended"
              ? "susp"
              : data.suspect_ring
              ? "ring?"
              : "trust"}
          </span>
        </div>
      </div>

      <div className="mt-1.5 flex flex-col items-center">
        <span className="max-w-[115px] truncate text-[11px] font-medium text-foreground">
          {data.name}
        </span>
        <span className="font-mono text-[10px] text-muted-foreground">
          {data.skillLabel}
        </span>
      </div>
    </motion.div>
  );
}
