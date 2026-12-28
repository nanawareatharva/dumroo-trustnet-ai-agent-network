"""Writer Agent: drafts a cited research brief from Researcher bullets."""

from __future__ import annotations

from typing import Any

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL


class WriterAgent(BaseAgent):
    """Worker agent offering the 'content.draft' skill."""

    def __init__(
        self,
        name: str = "writer-01",
        owner: str = "team-dumroo",
        port: int = 8002,
        registry_url: str = DEFAULT_REGISTRY_URL,
        **kwargs: Any,
    ) -> None:
        skills = [
            {
                "id": "content.draft",
                "name": "Draft Cited Research Brief",
                "description": "Synthesizes bullet facts into a concise cited brief.",
                "tags": ["writing", "synthesis", "brief"],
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
        payload = envelope.get("payload", {})
        title = payload.get("title", "Research Brief")
        bullets: list[dict[str, Any]] = payload.get("bullets", [])

        sentences: list[str] = []
        for b in bullets:
            bid = b["id"]
            fact = b["fact"].rstrip(".")
            sentences.append(f"{fact} [{bid}].")

        brief = f"{title}: " + " ".join(sentences)
        return {
            "title": title,
            "brief": brief,
            "word_count": len(brief.split()),
        }
