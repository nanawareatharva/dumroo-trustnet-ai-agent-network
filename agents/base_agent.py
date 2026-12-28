"""Shared BaseAgent: Ed25519 identity, A2A-style Agent Card, signing, and FastAPI server."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException

from registry.crypto import compute_agent_id, generate_keypair, sign_dict, verify_dict

DEFAULT_REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:8000")
DEFAULT_KEYS_DIR = Path(os.getenv("AGENT_KEYS_DIR", "keys"))


class BaseAgent:
    """Base class for all network agents (workers, coordinator, and test attackers)."""

    def __init__(
        self,
        name: str,
        owner: str,
        skills: list[dict[str, Any]],
        permissions: list[str],
        port: int,
        host: str = "127.0.0.1",
        registry_url: str = DEFAULT_REGISTRY_URL,
        keys_dir: Path = DEFAULT_KEYS_DIR,
        ephemeral_keys: bool = False,
    ) -> None:
        self.name = name
        self.owner = owner
        self.skills = skills
        self.permissions = permissions
        self.host = host
        self.port = port
        self.registry_url = registry_url.rstrip("/")
        self.keys_dir = keys_dir
        self.endpoint = f"http://{self.host}:{self.port}/inbox"

        self.private_key, self.public_key = self._load_or_create_keys(ephemeral_keys)
        self.agent_id = compute_agent_id(self.public_key)
        self.card = self._build_signed_card()

    def _load_or_create_keys(self, ephemeral: bool) -> tuple[str, str]:
        if ephemeral:
            return generate_keypair()
        self.keys_dir.mkdir(parents=True, exist_ok=True)
        key_file = self.keys_dir / f"{self.name}.json"
        if key_file.exists():
            data = json.loads(key_file.read_text(encoding="utf-8"))
            return data["private_key"], data["public_key"]
        priv, pub = generate_keypair()
        key_file.write_text(
            json.dumps({"private_key": priv, "public_key": pub}, indent=2),
            encoding="utf-8",
        )
        return priv, pub

    def _build_signed_card(self) -> dict[str, Any]:
        """Build an A2A-aligned Agent Card with self-certifying Ed25519 signature."""
        card: dict[str, Any] = {
            "schemaVersion": "1.0",
            "agent_id": self.agent_id,
            "name": self.name,
            "public_key": self.public_key,
            "owner": self.owner,
            "skills": self.skills,
            "permissions": self.permissions,
            "endpoint": self.endpoint,
            "supportedInterfaces": [
                {"url": self.endpoint, "protocolBinding": "HTTP", "protocolVersion": "1.0"}
            ],
            "defaultInputModes": ["application/json"],
            "defaultOutputModes": ["application/json"],
            "issued_at": datetime.now(timezone.utc).isoformat(),
        }
        card["signature"] = sign_dict(card, self.private_key)
        return card

    def build_envelope(
        self,
        to_id: str,
        msg_type: str,
        task_id: str,
        payload: dict[str, Any],
        from_override: str | None = None,
        deliver: bool = True,
    ) -> dict[str, Any]:
        """Create and sign a standard inter-agent message envelope."""
        envelope: dict[str, Any] = {
            "msg_id": str(uuid.uuid4()),
            "from": from_override or self.agent_id,
            "to": to_id,
            "type": msg_type,
            "task_id": task_id,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nonce": uuid.uuid4().hex,
        }
        if not deliver:
            envelope["deliver"] = False
        envelope["signature"] = sign_dict(envelope, self.private_key)
        return envelope

    def register(self, client: httpx.Client | None = None) -> dict[str, Any]:
        """Publish this agent's signed Agent Card to the Registry."""
        if client is not None:
            resp = client.post(f"{self.registry_url}/registry/agents", json=self.card, timeout=10.0)
            resp.raise_for_status()
            return resp.json()
        with httpx.Client(timeout=10.0) as c:
            resp = c.post(f"{self.registry_url}/registry/agents", json=self.card)
            resp.raise_for_status()
            return resp.json()

    def discover(
        self,
        skill_id: str,
        task_id: str | None = None,
        client: httpx.Client | None = None,
    ) -> list[dict[str, Any]]:
        """Query the Registry for agents offering a skill, ranked by trust score."""
        params: dict[str, str] = {"skill": skill_id, "requester": self.agent_id}
        if task_id:
            params["task_id"] = task_id
        if client is not None:
            resp = client.get(
                f"{self.registry_url}/registry/discover",
                params=params,
                timeout=10.0,
            )
            resp.raise_for_status()
            return resp.json()["agents"]
        with httpx.Client(timeout=10.0) as c:
            resp = c.get(
                f"{self.registry_url}/registry/discover",
                params=params,
            )
            resp.raise_for_status()
            return resp.json()["agents"]

    def relay(self, envelope: dict[str, Any], client: httpx.Client | None = None) -> dict[str, Any]:
        """Send a signed envelope through the Registry relay so it is verified and logged."""
        if client is not None:
            resp = client.post(f"{self.registry_url}/registry/inbox", json=envelope, timeout=15.0)
            resp.raise_for_status()
            return resp.json()
        with httpx.Client(timeout=15.0) as c:
            resp = c.post(f"{self.registry_url}/registry/inbox", json=envelope)
            resp.raise_for_status()
            return resp.json()

    def handle_task_request(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """Override in worker subclasses to process a task_request and return result payload."""
        raise NotImplementedError("Subclasses must implement handle_task_request")

    def create_app(self) -> FastAPI:
        """Build the FastAPI app exposing the Agent Card and /inbox endpoint."""
        app = FastAPI(title=f"Agent: {self.name}")

        @app.get("/.well-known/agent-card.json")
        @app.get("/.well-known/agent.json")
        def get_agent_card() -> dict[str, Any]:
            return self.card

        @app.post("/inbox")
        def receive_message(envelope: dict[str, Any]) -> dict[str, Any]:
            if envelope.get("to") != self.agent_id:
                raise HTTPException(status_code=400, detail="Recipient agent_id mismatch")
            if envelope.get("type") == "task_request":
                result_payload = self.handle_task_request(envelope)
                reply = self.build_envelope(
                    to_id=envelope["from"],
                    msg_type="task_result",
                    task_id=envelope["task_id"],
                    payload=result_payload,
                )
                return {"status": "ok", "reply": reply}
            return {"status": "received", "msg_id": envelope.get("msg_id")}

        return app
