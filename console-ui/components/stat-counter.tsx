"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

type StatCounterProps = {
  label: string;
  value: number;
  suffix?: string;
  decimals?: number;
  hint?: string;
  highlight?: boolean;
};

export function StatCounter({
  label,
  value,
  suffix = "",
  decimals = 0,
  hint,
  highlight = false,
}: StatCounterProps) {
  const [display, setDisplay] = useState(value);
  const prevRef = useRef(value);

  useEffect(() => {
    const start = prevRef.current;
    const end = value;
    prevRef.current = end;
    if (start === end) {
      setDisplay(end);
      return;
    }
    const duration = 420;
    const startTime = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const t = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplay(start + (end - start) * eased);
      if (t < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        setDisplay(end);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);

  const formatted =
    decimals > 0 ? display.toFixed(decimals) : Math.round(display).toString();

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-xl border border-border bg-surface p-4",
        highlight && "border-accent-violet/40 shadow-[0_0_28px_-12px_rgba(124,58,237,0.55)]"
      )}
    >
      {highlight && (
        <div className="accent-gradient pointer-events-none absolute inset-x-0 top-0 h-[2px]" />
      )}
      <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
        {label}
      </div>
      <div className="mt-2 flex items-baseline gap-1">
        <span
          className={cn(
            "font-mono text-3xl font-semibold tracking-tight tabular-nums",
            highlight ? "accent-gradient-text" : "text-foreground"
          )}
        >
          {formatted}
        </span>
        {suffix && (
          <span className="font-mono text-xs text-muted-foreground">{suffix}</span>
        )}
      </div>
      {hint && <div className="mt-1 text-[11px] text-muted-foreground">{hint}</div>}
    </div>
  );
}
