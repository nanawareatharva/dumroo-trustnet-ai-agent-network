"use client";

import * as Collapsible from "@radix-ui/react-collapsible";
import { CheckCircle2, ChevronDown, ShieldCheck, XCircle } from "lucide-react";
import { useState } from "react";
import type { TaskTraceResponse } from "@/lib/types";
import { formatDateTime, shortId } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

function describeStep(
  eventType: string,
  payload: Record<string, unknown>,
  agentsMap: Record<string, string>
): string {
  const from = agentsMap[String(payload.from ?? payload.claimed_from ?? "")] ?? shortId(String(payload.from ?? payload.claimed_from ?? ""));
  const to = String(payload.to) === "registry" ? "Registry" : agentsMap[String(payload.to ?? "")] ?? shortId(String(payload.to ?? ""));
  if (eventType === "DISCOVERY_QUERY") {
    const selected = String(payload.selected_name ?? payload.selected ?? "none");
    return `Autonomous discovery for skill "${String(payload.skill ?? "?")}" ranked ${String(payload.candidate_count ?? 0)} candidate(s) and picked ${selected}.`;
  }
  if (eventType === "SIGNATURE_INVALID") {
    return `Signature check FAILED: message claiming to be from ${from} was rejected and logged.`;
  }
  if (eventType === "MESSAGE_RELAYED") {
    return `${from} sent signed ${String(payload.type ?? "message")} to ${to} — Ed25519 signature verified.`;
  }
  if (eventType === "TRUST_UPDATED") {
    const ratee = agentsMap[String(payload.ratee ?? "")] ?? shortId(String(payload.ratee ?? ""));
    return `Trust updated for ${ratee}: ${Number(payload.old_score ?? 0).toFixed(4)} → ${Number(payload.new_score ?? 0).toFixed(4)} (outcome=${String(payload.outcome ?? "?")}).`;
  }
  return `${eventType} recorded in the hash-chained ledger.`;
}

export function TaskStepper({ trace }: { trace: TaskTraceResponse }) {
  const [openSeqs, setOpenSeqs] = useState<Record<number, boolean>>({});
  const briefStep = trace.steps.find(
    (s) =>
      s.envelope?.type === "task_result" &&
      typeof s.envelope?.payload?.brief === "string"
  );
  const generatedBrief = briefStep?.envelope?.payload?.brief as string | undefined;

  return (
    <div className="space-y-4">
      {generatedBrief && (
        <div className="rounded-xl border border-border bg-surface p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Generated Research Brief
          </div>
          <p className="mt-2 text-xs leading-relaxed text-foreground">{generatedBrief}</p>
        </div>
      )}
      {trace.certificate && (
        <div className="rounded-xl border border-accent-violet/40 bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Badge variant="verified">
                <ShieldCheck className="h-3 w-3" />
                Signed Provenance Certificate
              </Badge>
              <span className="font-mono text-[10px] text-muted-foreground">
                {formatDateTime(trace.certificate.issued_at)}
              </span>
            </div>
          </div>
          <p className="mt-2.5 text-sm leading-relaxed text-foreground">
            {trace.certificate.summary}
          </p>
          <div className="mt-2 font-mono text-[10px] text-muted-foreground break-all">
            sig: {trace.certificate.signature}
          </div>
        </div>
      )}

      <div className="relative space-y-3 pl-7">
        <div className="pointer-events-none absolute bottom-4 left-[11px] top-4 w-px bg-border" />
        {trace.steps.map((step) => {
          const isOpen = Boolean(openSeqs[step.seq]);
          return (
            <div key={step.seq} className="relative">
              <div
                className={`absolute -left-7 top-3 flex h-6 w-6 items-center justify-center rounded-full border ${
                  step.verified
                    ? "border-status-green/50 bg-status-green/15 text-status-green"
                    : "border-status-red/50 bg-status-red/15 text-status-red"
                }`}
              >
                {step.verified ? (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                ) : (
                  <XCircle className="h-3.5 w-3.5" />
                )}
              </div>

              <div className="rounded-xl border border-border bg-surface p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] text-muted-foreground">
                      #{step.seq}
                    </span>
                    <span className="text-xs font-semibold text-foreground">
                      {step.event_type}
                    </span>
                    <Badge variant={step.verified ? "verified" : "red"}>
                      {step.verified ? "signature verified" : "signature invalid"}
                    </Badge>
                  </div>
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {formatDateTime(step.timestamp)}
                  </span>
                </div>

                <p className="mt-2 text-xs text-muted-foreground">
                  {describeStep(step.event_type, step.payload, trace.agents_map)}
                </p>

                <Collapsible.Root
                  open={isOpen}
                  onOpenChange={(v) => setOpenSeqs((prev) => ({ ...prev, [step.seq]: v }))}
                >
                  <Collapsible.Trigger className="mt-3 inline-flex items-center gap-1 font-mono text-[11px] text-muted-foreground hover:text-foreground cursor-pointer">
                    <ChevronDown
                      className={`h-3.5 w-3.5 transition-transform ${isOpen ? "rotate-180" : ""}`}
                    />
                    {isOpen ? "Hide raw signed envelope" : "Inspect raw signed envelope"}
                  </Collapsible.Trigger>
                  <Collapsible.Content className="mt-2">
                    <pre className="max-h-72 overflow-auto rounded-lg border border-border bg-background p-3 font-mono text-[11px] leading-relaxed text-foreground">
                      {JSON.stringify(step.envelope ?? step.payload, null, 2)}
                    </pre>
                  </Collapsible.Content>
                </Collapsible.Root>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
