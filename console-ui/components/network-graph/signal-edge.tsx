"use client";

import { BaseEdge, getSmoothStepPath, type Edge, type EdgeProps } from "@xyflow/react";

export type SignalEdgeData = {
  verified: boolean;
  label?: string;
  active?: boolean;
};

export type SignalFlowEdge = Edge<SignalEdgeData, "signal">;

export function SignalEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
}: EdgeProps<SignalFlowEdge>) {
  const [edgePath] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  });

  const verified = data?.verified !== false;
  const strokeColor = verified ? "url(#trust-edge-grad)" : "#EF4444";

  return (
    <g>
      <defs>
        <linearGradient id="trust-edge-grad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#7C3AED" />
          <stop offset="100%" stopColor="#06B6D4" />
        </linearGradient>
      </defs>
      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: strokeColor,
          strokeWidth: verified ? 2 : 2.5,
          strokeDasharray: verified ? undefined : "6 4",
          opacity: data?.active ? 0.95 : 0.45,
        }}
      />
      {/* Travelling signal dot: completes for verified, stutters & stops partway for failed sig */}
      {data?.active &&
        (verified ? (
          <circle r="4.5" fill="#06B6D4">
            <animateMotion dur="0.9s" repeatCount="1" path={edgePath} fill="freeze" />
          </circle>
        ) : (
          <circle r="5" fill="#EF4444">
            <animateMotion
              dur="0.8s"
              repeatCount="1"
              keyPoints="0;0.38;0.3;0.42;0.4"
              keyTimes="0;0.4;0.6;0.85;1"
              calcMode="linear"
              path={edgePath}
              fill="freeze"
            />
          </circle>
        ))}
    </g>
  );
}
