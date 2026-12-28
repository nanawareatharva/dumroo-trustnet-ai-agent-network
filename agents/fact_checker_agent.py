"""Fact-Checker Agent: automated claim-level verification against source bullets."""

from __future__ import annotations

import re
from typing import Any

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "by",
    "is", "are", "was", "were", "that", "this", "as", "it", "its", "from", "into",
    "not", "no", "can", "will", "be", "at", "per", "every", "each",
}


def _tokenize(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9\-]+", text.lower()))
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def verify_brief_against_bullets(brief: str, bullets: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify every sentence in the brief traces back to at least one bullet."""
    # Strip optional leading "Title: " prefix on the first sentence
    body = brief.split(": ", 1)[1] if ": " in brief else brief
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]

    bullet_map: dict[str, set[str]] = {}
    for b in bullets:
        kws = {k.lower() for k in b.get("keywords", [])} | _tokenize(b.get("fact", ""))
        bullet_map[b["id"]] = kws

    unsupported: list[str] = []
    supported_count = 0

    for sentence in raw_sentences:
        cited_ids = re.findall(r"\[(B\d+)\]", sentence)
        sent_tokens = _tokenize(sentence)
        is_supported = False

        if cited_ids:
            for cid in cited_ids:
                if cid in bullet_map and (sent_tokens & bullet_map[cid]):
                    is_supported = True
                    break
        else:
            # Allow uncited paraphrase only if >= 2 key terms match a single bullet
            for kws in bullet_map.values():
                if len(sent_tokens & kws) >= 2:
                    is_supported = True
                    break

        if is_supported:
            supported_count += 1
        else:
            unsupported.append(sentence)

    return {
        "passed": len(unsupported) == 0 and len(raw_sentences) > 0,
        "supported_count": supported_count,
        "total_sentences": len(raw_sentences),
        "unsupported_claims": unsupported,
    }


class FactCheckerAgent(BaseAgent):
    """Worker agent offering the 'qa.verify' skill."""

    def __init__(
        self,
        name: str = "fact-checker-01",
        owner: str = "team-dumroo",
        port: int = 8003,
        registry_url: str = DEFAULT_REGISTRY_URL,
        **kwargs: Any,
    ) -> None:
        skills = [
            {
                "id": "qa.verify",
                "name": "Verify Brief Citations",
                "description": "Checks every sentence in a brief against source bullets.",
                "tags": ["qa", "fact-check", "verification"],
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
        brief = payload.get("brief", "")
        bullets = payload.get("bullets", [])
        return verify_brief_against_bullets(brief, bullets)
