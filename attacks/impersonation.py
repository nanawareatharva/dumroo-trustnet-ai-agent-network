"""Attack 1: Impersonation — bad agent spoofs another agent's 'from' ID using its own key."""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL


def run_attack(registry_url: str = DEFAULT_REGISTRY_URL) -> None:
    print("=== Attack 1: Impersonation ===")
    agents = httpx.get(f"{registry_url}/registry/agents", timeout=10.0).json()["agents"]
    if len(agents) < 2:
        raise RuntimeError("Need at least 2 registered agents. Run `python run_demo.py --serve` first.")

    victim = agents[0]
    target = agents[1]
    victim_before = victim["trust_score"]

    rogue = BaseAgent(
        name="rogue-impersonator",
        owner="attacker-org",
        skills=[],
        permissions=["can_initiate_tasks"],
        port=8091,
        registry_url=registry_url,
        ephemeral_keys=True,
    )
    rogue.register()
    rogue_before = 0.5

    print(f"Victim: {victim['name']} ({victim['agent_id']}) | trust_before={victim_before}")
    print(f"Rogue:  {rogue.name} ({rogue.agent_id}) | trust_before={rogue_before}")
    print("Attempting to send a task_request claiming 'from' = victim, signed with rogue's key...")

    spoofed_env = rogue.build_envelope(
        to_id=target["agent_id"],
        msg_type="task_request",
        task_id=str(uuid.uuid4()),
        payload={"skill_id": "content.draft", "topic": "agent-identity"},
        from_override=victim["agent_id"],
    )

    resp = httpx.post(f"{registry_url}/registry/inbox", json=spoofed_env, timeout=10.0)
    print(f"Registry Response: HTTP {resp.status_code} -> {resp.json()}")

    updated = {
        a["agent_id"]: a
        for a in httpx.get(f"{registry_url}/registry/agents", timeout=10.0).json()["agents"]
    }
    print(f"Victim trust_after: {updated[victim['agent_id']]['trust_score']} (unchanged)")
    print(f"Rogue  trust_after: {updated[rogue.agent_id]['trust_score']} (penalized)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    args = parser.parse_args()
    run_attack(args.registry_url)
