import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
import type { AgentStatus } from "@/lib/types";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none",
  {
    variants: {
      variant: {
        default: "border-border bg-surface-elevated text-foreground",
        verified: "border-transparent accent-gradient text-white",
        green: "border-status-green/40 bg-status-green/15 text-status-green",
        amber: "border-status-amber/40 bg-status-amber/15 text-status-amber",
        red: "border-status-red/40 bg-status-red/15 text-status-red",
        slate: "border-status-slate/40 bg-status-slate/15 text-status-slate",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function StatusBadge({ status }: { status: AgentStatus }) {
  const variant =
    status === "active"
      ? "green"
      : status === "probation"
      ? "amber"
      : status === "quarantined"
      ? "red"
      : "slate";
  return <Badge variant={variant}>{status}</Badge>;
}
