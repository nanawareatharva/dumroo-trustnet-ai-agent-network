"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  useNodesState,
  useEdgesState,
  type NodeMouseHandler,
} from "@xyflow/react";
import type { AgentSummary, LedgerEvent } from "@/lib/types";
import { useEventStream } from "@/hooks/use-event-stream";
import { AgentNode, type AgentFlowNode } from "./agent-node";
import { SignalEdge, type SignalFlowEdge } from "./signal-edge";

const nodeTypes = { agent: AgentNode };
const edgeTypes = { signal: SignalEdge };

type NetworkGraphProps = {
  agents: AgentSummary[];
  recentEvents: LedgerEvent[];
};

export function NetworkGraph({ agents, recentEvents }: NetworkGraphProps) {
  const router = useRouter();
  const { lastTransit } = useEventStream();
  const [activeEdgeMap, setActiveEdgeMap] = useState<
    Record<string, { from: string; to: string; verified: boolean; ts: number }>
  >({});

  // Seed edges from the most recent logged message exchanges so the graph looks alive on load
  useEffect(() => {
    const initial: Record<string, { from: string; to: string; verified: boolean; ts: number }> = {};
    const agentIds = new Set(agents.map((a) => a.agent_id));
    for (const ev of recentEvents.slice(-20)) {
      if (ev.event_type === "MESSAGE_RELAYED" || ev.event_type === "SIGNATURE_INVALID") {
        const from = String(ev.payload?.from ?? ev.payload?.claimed_from ?? "");
        const to = String(ev.payload?.to ?? "");
        if (agentIds.has(from) && agentIds.has(to) && from !== to) {
          initial[`${from}->${to}`] = {
            from,
            to,
            verified: ev.event_type !== "SIGNATURE_INVALID" && ev.payload?.verified !== false,
            ts: 0,
          };
        }
      }
    }
    setActiveEdgeMap((prev) => (Object.keys(prev).length === 0 ? initial : prev));
  }, [agents, recentEvents]);

  // Animate real-time WebSocket transit dot
  useEffect(() => {
    if (!lastTransit) return;
    const key = `${lastTransit.from}->${lastTransit.to}`;
    setActiveEdgeMap((prev) => ({
      ...prev,
      [key]: {
        from: lastTransit.from,
        to: lastTransit.to,
        verified: lastTransit.verified,
        ts: lastTransit.timestamp,
      },
    }));
    const timer = setTimeout(() => {
      setActiveEdgeMap((prev) => {
        const next = { ...prev };
        if (next[key]?.ts === lastTransit.timestamp) {
          next[key] = { ...next[key], ts: 0 };
        }
        return next;
      });
    }, 1800);
    return () => clearTimeout(timer);
  }, [lastTransit]);

  const computedNodes = useMemo<AgentFlowNode[]>(() => {
    // Place nodes in clean non-overlapping rows: core pipeline first, then others below
    const coreNames = new Set(["coordinator-01", "researcher-01", "writer-01", "fact-checker-01"]);
    const core = agents.filter((a) => coreNames.has(a.name));
    const others = agents.filter((a) => !coreNames.has(a.name));
    const ordered = [...core, ...others];

    const cols = ordered.length <= 4 ? ordered.length : 4;
    const xGap = 200;
    const yGap = 155;

    return ordered.map((agent, idx) => {
      const row = Math.floor(idx / cols);
      const col = idx % cols;
      const itemsInRow = Math.min(cols, ordered.length - row * cols);
      const rowWidth = (itemsInRow - 1) * xGap;
      const x = 440 - rowWidth / 2 + col * xGap;
      const y = 90 + row * yGap;
      const skillLabel =
        agent.skills.length > 0 ? agent.skills[0].id : "coordinator";
      return {
        id: agent.agent_id,
        type: "agent",
        position: { x, y },
        data: {
          agent_id: agent.agent_id,
          name: agent.name,
          trust_score: agent.trust_score,
          status: agent.status,
          suspect_ring: agent.suspect_ring,
          skillLabel,
        },
      };
    });
  }, [agents]);

  const computedEdges = useMemo<SignalFlowEdge[]>(() => {
    const ids = new Set(agents.map((a) => a.agent_id));
    return Object.entries(activeEdgeMap)
      .filter(([, e]) => ids.has(e.from) && ids.has(e.to))
      .map(([key, e]) => ({
        id: key,
        source: e.from,
        target: e.to,
        type: "signal",
        data: {
          verified: e.verified,
          active: e.ts > 0,
        },
      }));
  }, [activeEdgeMap, agents]);

  const [nodes, setNodes, onNodesChange] = useNodesState<AgentFlowNode>(computedNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<SignalFlowEdge>(computedEdges);

  useEffect(() => {
    setNodes((prev) => {
      const posMap = new Map(prev.map((n) => [n.id, n.position]));
      return computedNodes.map((n) => ({
        ...n,
        position: posMap.get(n.id) ?? n.position,
      }));
    });
  }, [computedNodes, setNodes]);

  useEffect(() => {
    setEdges(computedEdges);
  }, [computedEdges, setEdges]);

  const onNodeClick: NodeMouseHandler<AgentFlowNode> = (_evt, node) => {
    router.push(`/agents/${node.id}`);
  };

  return (
    <div className="relative h-[470px] w-full overflow-hidden rounded-xl border border-border bg-surface">
      <div className="pointer-events-none absolute left-3 top-3 z-10 flex items-center gap-2 rounded-md border border-border bg-background/85 px-2.5 py-1 text-[11px] backdrop-blur">
        <span className="font-medium text-foreground">Live Agent Network</span>
        <span className="text-muted-foreground">· Click a node to inspect</span>
      </div>
      <ReactFlow
        key={agents.length}
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={onNodeClick}
        fitView
        fitViewOptions={{ padding: 0.28 }}
      >
        <Background color="rgba(144,144,166,0.12)" gap={24} />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          style={{ width: 112, height: 74 }}
          nodeColor={(node) => {
            const d = node.data as AgentFlowNode["data"] | undefined;
            if (!d) return "#7C3AED";
            if (d.status === "quarantined") return "#EF4444";
            if (d.status === "suspended") return "#64748B";
            if (d.suspect_ring) return "#F59E0B";
            return "#06B6D4";
          }}
          maskColor="rgba(10,10,15,0.65)"
        />
      </ReactFlow>
    </div>
  );
}
