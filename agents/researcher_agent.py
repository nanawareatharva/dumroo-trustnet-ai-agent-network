"""Researcher Agent: gathers structured, cited facts from offline fixture data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL

FIXTURES_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "topics.json"


class ResearcherAgent(BaseAgent):
    """Worker agent offering the 'research.gather' skill."""

    def __init__(
        self,
        name: str = "researcher-01",
        owner: str = "team-dumroo",
        port: int = 8001,
        registry_url: str = DEFAULT_REGISTRY_URL,
        **kwargs: Any,
    ) -> None:
        skills = [
            {
                "id": "research.gather",
                "name": "Gather Cited Facts",
                "description": "Retrieves 3-5 verified bullet facts with source IDs for a given topic.",
                "tags": ["research", "facts", "citations"],
                "input_modes": ["application/json"],
                "output_modes": ["application/json"],
            }
        ]
        super().__init__(
            name=name,
            owner=owner,
            skills=skills,
            permissions=["can_accept_tasks"],
            port=port,
            registry_url=registry_url,
            **kwargs,
        )

    def handle_task_request(self, envelope: dict[str, Any]) -> dict[str, Any]:
        topic = envelope.get("payload", {}).get("topic", "agent-identity")
        topics = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
        entry = topics.get(topic) or next(iter(topics.values()))
        return {
            "topic": topic,
            "title": entry["title"],
            "bullets": entry["bullets"],
        }
