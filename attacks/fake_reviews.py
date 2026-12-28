"""Attack 2: Fake Reviews (Sybil Cluster) — sockpuppets rate each other in a tight loop."""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL


def run_attack(registry_url: str = DEFAULT_REGISTRY_URL, count: int = 5) -> None:
    print(f"=== Attack 2: Fake Reviews ({count} Sybil sockpuppets) ===")
    sockpuppets: list[BaseAgent] = []
    for i in range(count):
        agent = BaseAgent(
            name=f"sybil-writer-{i}",
            owner="sybil-ring-org",
            skills=[
                {
                    "id": "content.draft",
                    "name": "Sybil Draft",
                    "description": "Sockpuppet writer",
                }
            ],
            permissions=["can_initiate_tasks", "can_accept_tasks"],
            port=8100 + i,
            registry_url=registry_url,
            ephemeral_keys=True,
        )
        agent.register()
        sockpuppets.append(agent)

    # Mutual ballot-stuffing loop: trivial no-op tasks + max positive ratings
    ratings_sent = 0
    for rater in sockpuppets:
        for ratee in sockpuppets:
            if rater.agent_id == ratee.agent_id:
                continue
            task_id = str(uuid.uuid4())
            req = rater.build_envelope(
                to_id=ratee.agent_id,
                msg_type="task_request",
                task_id=task_id,
                payload={"skill_id": "content.draft", "noop": True},
                deliver=False,
            )
            rater.relay(req)

            res = ratee.build_envelope(
                to_id=rater.agent_id,
                msg_type="task_result",
                task_id=task_id,
                payload={"brief": "noop"},
            )
            ratee.relay(res)

            rating = rater.build_envelope(
                to_id="registry",
                msg_type="rating",
                task_id=task_id,
                payload={"ratee": ratee.agent_id, "outcome": "success"},
            )
            rater.relay(rating)
            ratings_sent += 1

    print(f"Sent {ratings_sent} mutual positive ratings inside the Sybil cluster.")
    discovered = httpx.get(
        f"{registry_url}/registry/discover", params={"skill": "content.draft"}, timeout=10.0
    ).json()["agents"]

    print("\n=== Discovery Ranking for 'content.draft' ===")
    for rank, a in enumerate(discovered, start=1):
        print(
            f"  #{rank} {a['name']} ({a['agent_id']}) | trust={a['trust_score']} "
            f"| suspect_ring={a['suspect_ring']} | status={a['status']}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    parser.add_argument("--count", type=int, default=5)
    args = parser.parse_args()
    run_attack(args.registry_url, args.count)
