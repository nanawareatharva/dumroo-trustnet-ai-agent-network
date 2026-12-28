"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TrustHistoryPoint } from "@/lib/types";
import { formatTime, shortId } from "@/lib/utils";

type TrustChartProps = {
  history: TrustHistoryPoint[];
};

export function TrustChart({ history }: TrustChartProps) {
  const data = history.map((pt, idx) => ({
    ...pt,
    label: formatTime(pt.timestamp),
    idx,
  }));

  if (data.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-lg border border-border bg-surface text-xs text-muted-foreground">
        No trust history recorded yet.
      </div>
    );
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 10, right: 16, left: -16, bottom: 4 }}>
          <defs>
            <linearGradient id="trustLineGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#7C3AED" />
              <stop offset="100%" stopColor="#06B6D4" />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(144,144,166,0.12)" />
          <XAxis
            dataKey="label"
            tick={{ fill: "#9090a6", fontSize: 10 }}
            axisLine={{ stroke: "#232333" }}
            tickLine={false}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.3, 0.5, 0.75, 1]}
            tick={{ fill: "#9090a6", fontSize: 10 }}
            axisLine={{ stroke: "#232333" }}
            tickLine={false}
          />
          <ReferenceLine
            y={0.3}
            stroke="#EF4444"
            strokeDasharray="4 4"
            label={{ value: "quarantine (0.30)", fill: "#EF4444", fontSize: 10, position: "insideBottomRight" }}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as TrustHistoryPoint & { label: string };
              const sign = p.delta > 0 ? "+" : "";
              return (
                <div className="rounded-lg border border-border bg-surface-elevated p-2.5 text-[11px] shadow-xl">
                  <div className="font-mono font-semibold text-foreground">
                    score: {p.score.toFixed(4)} ({sign}
                    {p.delta.toFixed(4)})
                  </div>
                  <div className="mt-1 text-muted-foreground">
                    outcome: <span className="text-foreground">{p.outcome}</span>
                  </div>
                  {p.task_id && (
                    <div className="font-mono text-muted-foreground">
                      task: {shortId(p.task_id, 12)}
                    </div>
                  )}
                  <div className="font-mono text-muted-foreground">
                    rater weight: {p.rater_trust.toFixed(2)}
                  </div>
                </div>
              );
            }}
          />
          <Line
            type="monotone"
            dataKey="score"
            stroke="url(#trustLineGrad)"
            strokeWidth={2.5}
            dot={{ r: 4, fill: "#06B6D4", stroke: "#0a0a0f", strokeWidth: 1.5 }}
            activeDot={{ r: 6, fill: "#7C3AED" }}
            animationDuration={400}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
