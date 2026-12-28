"""One-command demo: boots Registry + 3 Worker Agents + Coordinator and runs the pipeline."""

from __future__ import annotations

import argparse
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from agents.coordinator_agent import CoordinatorAgent
from agents.fact_checker_agent import FactCheckerAgent
from agents.researcher_agent import ResearcherAgent
from agents.writer_agent import WriterAgent
from registry.main import create_app


def _start_server(app: Any, host: str, port: int) -> uvicorn.Server:
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server


def _wait_ready(url: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.15)
    raise RuntimeError(f"Service at {url} did not start in time")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Dumroo AI Agent Network demo.")
    parser.add_argument("--topic", default="agent-identity", help="Topic from fixtures/topics.json")
    parser.add_argument("--serve", action="store_true", help="Keep servers running after demo")
    parser.add_argument("--reset", action="store_true", help="Wipe data/ and keys/ before booting for a clean rehearsal")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"), help="Registry bind host")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")), help="Registry bind port")
    args = parser.parse_args()

    if args.reset:
        for folder in (Path("data"), Path("keys")):
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)
        print("Reset data/ and keys/ for a clean demo state.")

    registry_url = f"http://127.0.0.1:{args.port}"
    reg_server = _start_server(create_app(), args.host, args.port)
    _wait_ready(f"{registry_url}/health")

    researcher = ResearcherAgent(port=8001, registry_url=registry_url)
    writer = WriterAgent(port=8002, registry_url=registry_url)
    checker = FactCheckerAgent(port=8003, registry_url=registry_url)
    coordinator = CoordinatorAgent(port=8004, registry_url=registry_url)

    servers = [reg_server]
    for agent in (researcher, writer, checker, coordinator):
        servers.append(_start_server(agent.create_app(), "127.0.0.1", agent.port))
        _wait_ready(f"http://127.0.0.1:{agent.port}/.well-known/agent-card.json")
        agent.register()

    print("\n=== Registered Agents ===")
    agents_list = httpx.get(f"{registry_url}/registry/agents").json()["agents"]
    for a in agents_list:
        print(f"  - {a['name']} ({a['agent_id']}) | trust={a['trust_score']} | status={a['status']}")

    print(f"\n=== Running Autonomous Pipeline (topic='{args.topic}') ===")
    result = coordinator.run_pipeline(topic=args.topic)
    print(f"Researcher: {result['researcher']} | Fact-Checker: {result['checker']}")
    print(f"Attempts: {result['attempts']}")
    print(f"\nFinal Verified Brief:\n  {result['final_brief']}")
    print(f"Verification: {result['verification']}")

    print("\n=== Signed Provenance Certificates ===")
    prov = httpx.get(f"{registry_url}/registry/provenance").json()
    for cert in prov["certificates"][:5]:
        print(f"  * {cert['summary']}")

    events = httpx.get(f"{registry_url}/registry/events").json()
    print(f"\nLedger Chain Valid: {events['chain_valid']} ({events['count']} events logged)")

    if args.serve:
        print(f"\nNetwork is live at http://{args.host}:{args.port} (Ctrl+C to stop). You can now run attacks/*.py or open console-ui.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass

    for s in servers:
        s.should_exit = True


if __name__ == "__main__":
    main()
