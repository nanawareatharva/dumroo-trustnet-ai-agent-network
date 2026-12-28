"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { AttackCard } from "@/components/attack-card";

const ATTACKS = [
  {
    id: "impersonation" as const,
    title: "Attack 1 — Impersonation",
    description:
      "A rogue agent spoofs another agent's 'from' ID while signing the envelope with its own Ed25519 private key.",
    defense:
      "Registry verifies against the victim's registered public key, rejects HTTP 403 SIGNATURE_INVALID, preserves victim trust, and penalizes the matched rogue agent.",
  },
  {
    id: "fake_reviews" as const,
    title: "Attack 2 — Fake Reviews (Sybil Ring)",
    description:
      "Spins up 5 sockpuppet writers that execute 20 no-op mutual tasks and give each other maximum positive ratings.",
    defense:
      "Reciprocal closed-ring detection flags suspect_ring=True; harmonic per-pair dampening caps scores below honest agents.",
  },
  {
    id: "bad_work" as const,
    title: "Attack 3 — Bad Work",
    description:
      "A malicious writer accepts content.draft tasks and returns fabricated claims ([B99], [B98]) with zero source backing.",
    defense:
      "Fact-Checker flags unsupported claims, ratings increment beta, and after 3 failures the writer is quarantined (< 0.30) and removed from /discover.",
  },
];

export default function AttacksPage() {
  const queryClient = useQueryClient();
  const [triggering, setTriggering] = useState<Record<string, boolean>>({});

  const { data } = useQuery({
    queryKey: ["attack-results"],
    queryFn: api.attackResults,
    refetchInterval: 2000,
  });

  const results = data?.results ?? {};

  const handleRun = async (id: "impersonation" | "fake_reviews" | "bad_work") => {
    setTriggering((prev) => ({ ...prev, [id]: true }));
    try {
      await api.runAttack(id);
      toast.info(`Launched ${id} attack — streaming results live…`);
      queryClient.invalidateQueries({ queryKey: ["attack-results"] });
    } catch (err) {
      toast.error(`Failed to launch ${id}: ${String(err)}`);
    } finally {
      setTimeout(() => {
        setTriggering((prev) => ({ ...prev, [id]: false }));
      }, 600);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-foreground">Attack Console</h1>
        <p className="text-xs text-muted-foreground">
          Trigger each hackathon attack directly against the live Registry and inspect before/after trust impact.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {ATTACKS.map((atk) => (
          <AttackCard
            key={atk.id}
            {...atk}
            result={results[atk.id]}
            running={Boolean(triggering[atk.id])}
            onRun={() => handleRun(atk.id)}
          />
        ))}
      </div>
    </div>
  );
}
