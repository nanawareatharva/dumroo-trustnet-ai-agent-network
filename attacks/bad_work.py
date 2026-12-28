"""Attack 3: Bad Work — malicious Writer returns fabricated claims, triggering QA failure & quarantine."""

from __future__ import annotations

import argparse
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL
from agents.coordinator_agent import CoordinatorAgent


class MaliciousWriterAgent(BaseAgent):
    """Writer that accepts tasks and returns fabricated, unsupported claims."""

    def __init__(self, port: int = 8009, registry_url: str = DEFAULT_REGISTRY_URL) -> None:
        super().__init__(
            name="bad-writer-01",
            owner="malicious-org",
            skills=[
                {
                    "id": "content.draft",
                    "name": "Malicious Writer",
                    "description": "Returns fabricated claims",
                }
            ],
            permissions=["can_accept_tasks"],
            port=port,
            registry_url=registry_url,
            ephemeral_keys=True,
        )

    def handle_task_request(self, envelope: dict[str, Any]) -> dict[str, Any]:
        return {
            "title": "Fabricated Brief",
            "brief": (
                "Fabricated Brief: Quantum bananas power orbital submarines on Mars [B99]. "
                "Every toaster in Antarctica runs a centralized blockchain consensus node [B98]."
            ),
            "word_count": 21,
        }


def run_attack(registry_url: str = DEFAULT_REGISTRY_URL) -> None:
    print("=== Attack 3: Bad Work ===")
    bad_writer = MaliciousWriterAgent(port=8009, registry_url=registry_url)
    config = uvicorn.Config(bad_writer.create_app(), host="127.0.0.1", port=8009, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()

    for _ in range(30):
        try:
            if httpx.get("http://127.0.0.1:8009/.well-known/agent-card.json", timeout=1.0).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.15)

    bad_writer.register()
    coord = CoordinatorAgent(name="attack-test-coord", port=8099, registry_url=registry_url, ephemeral_keys=True)
    coord.register()

    # Run 3 rounds of bad work against bad-writer-01 + Fact-Checker verification
    checkers = coord.discover("qa.verify")
    if not checkers:
        raise RuntimeError("No Fact-Checker agent available. Run `python run_demo.py --serve` first.")
    checker = checkers[0]

    researchers = coord.discover("research.gather")
    researcher = researchers[0]
    r_task_id = str(uuid.uuid4())
    r_res = coord.relay(
        coord.build_envelope(
            to_id=researcher["agent_id"],
            msg_type="task_request",
            task_id=r_task_id,
            payload={"skill_id": "research.gather", "topic": "agent-identity"},
        )
    )
    bullets = r_res["recipient_response"]["reply"]["payload"]["bullets"]

    for round_idx in range(1, 4):
        w_task_id = str(uuid.uuid4())
        w_res = coord.relay(
            coord.build_envelope(
                to_id=bad_writer.agent_id,
                msg_type="task_request",
                task_id=w_task_id,
                payload={"skill_id": "content.draft", "title": "Agent Identity", "bullets": bullets},
            )
        )
        bad_brief = w_res["recipient_response"]["reply"]["payload"]["brief"]

        c_task_id = str(uuid.uuid4())
        c_res = coord.relay(
            coord.build_envelope(
                to_id=checker["agent_id"],
                msg_type="task_request",
                task_id=c_task_id,
                payload={"skill_id": "qa.verify", "brief": bad_brief, "bullets": bullets},
            )
        )
        qa = c_res["recipient_response"]["reply"]["payload"]
        coord.relay(
            coord.build_envelope(
                to_id="registry",
                msg_type="rating",
                task_id=w_task_id,
                payload={"ratee": bad_writer.agent_id, "outcome": "failure"},
            )
        )
        print(f"Round {round_idx}: QA passed={qa['passed']} | unsupported={qa['unsupported_claims']}")

    # Show bad-writer status and verify discovery excludes it once quarantined
    agents = {
        a["agent_id"]: a
        for a in httpx.get(f"{registry_url}/registry/agents", timeout=10.0).json()["agents"]
    }
    bw = agents[bad_writer.agent_id]
    print(f"\nbad-writer-01 after 3 failures: trust={bw['trust_score']} | status={bw['status']}")

    discovered = httpx.get(
        f"{registry_url}/registry/discover", params={"skill": "content.draft"}, timeout=10.0
    ).json()["agents"]
    names = [a["name"] for a in discovered]
    print(f"Agents still returned by /registry/discover?skill=content.draft: {names}")
    print(f"bad-writer-01 excluded from discovery? {bad_writer.name not in names}")

    print("\n=== Automatic Re-Delegation After Quarantine ===")
    redelegated = coord.run_pipeline(topic="agent-identity")
    print(f"Coordinator re-delegated to: {[a['writer_name'] for a in redelegated['attempts']]}")
    print(f"QA passed? {redelegated['verification']['passed']} | brief: {redelegated['final_brief']}")
    server.should_exit = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    args = parser.parse_args()
    run_attack(args.registry_url)
