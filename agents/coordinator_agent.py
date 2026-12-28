"""Coordinator Agent: autonomously discovers workers and orchestrates the 3-agent pipeline."""

from __future__ import annotations

import uuid
from typing import Any

from agents.base_agent import BaseAgent, DEFAULT_REGISTRY_URL


class CoordinatorAgent(BaseAgent):
    """Orchestrator that discovers highest-trust partners without human selection."""

    def __init__(
        self,
        name: str = "coordinator-01",
        owner: str = "team-dumroo",
        port: int = 8004,
        registry_url: str = DEFAULT_REGISTRY_URL,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            name=name,
            owner=owner,
            skills=[],
            permissions=["can_initiate_tasks"],
            port=port,
            registry_url=registry_url,
            **kwargs,
        )

    def create_app(self) -> Any:
        """Extend BaseAgent FastAPI app with POST /run to trigger the pipeline via HTTP."""
        app = super().create_app()

        @app.post("/run")
        def trigger_pipeline(body: dict[str, Any] | None = None) -> dict[str, Any]:
            topic = (body or {}).get("topic", "agent-identity")
            return self.run_pipeline(topic=topic)

        return app

    def _delegate_and_rate(
        self,
        worker: dict[str, Any],
        skill_id: str,
        payload: dict[str, Any],
        rate_immediately: bool = True,
        task_id: str | None = None,
    ) -> tuple[str, dict[str, Any]]:
        tid = task_id or str(uuid.uuid4())
        req = self.build_envelope(
            to_id=worker["agent_id"],
            msg_type="task_request",
            task_id=tid,
            payload={"skill_id": skill_id, **payload},
        )
        res = self.relay(req)
        result_payload = res["recipient_response"]["reply"]["payload"]
        if rate_immediately:
            self.submit_rating(tid, worker["agent_id"], "success")
        return tid, result_payload

    def submit_rating(self, task_id: str, ratee_id: str, outcome: str) -> dict[str, Any]:
        rating_env = self.build_envelope(
            to_id="registry",
            msg_type="rating",
            task_id=task_id,
            payload={"ratee": ratee_id, "outcome": outcome},
        )
        return self.relay(rating_env)

    def run_pipeline(self, topic: str = "agent-identity") -> dict[str, Any]:
        """Execute discovery -> research -> draft -> verify -> automatic re-delegation if needed."""
        # 1. Discover & invoke Researcher
        res_task_id = str(uuid.uuid4())
        researchers = self.discover("research.gather", task_id=res_task_id)
        if not researchers:
            raise RuntimeError("No Researcher agent available")
        researcher = researchers[0]
        _, research_out = self._delegate_and_rate(
            researcher, "research.gather", {"topic": topic}, task_id=res_task_id
        )

        # 2. Discover Writers & Fact-Checker
        draft_task_id = str(uuid.uuid4())
        writers = self.discover("content.draft", task_id=draft_task_id)
        if not writers:
            raise RuntimeError("No Writer agent available")
        qa_task_id = str(uuid.uuid4())
        checkers = self.discover("qa.verify", task_id=qa_task_id)
        if not checkers:
            raise RuntimeError("No Fact-Checker agent available")
        checker = checkers[0]

        attempts: list[dict[str, Any]] = []
        final_brief = None
        final_verification = None

        for idx, writer in enumerate(writers):
            w_tid = draft_task_id if idx == 0 else str(uuid.uuid4())
            writer_task_id, draft_out = self._delegate_and_rate(
                writer,
                "content.draft",
                {"title": research_out["title"], "bullets": research_out["bullets"]},
                rate_immediately=False,
                task_id=w_tid,
            )
            q_tid = qa_task_id if idx == 0 else str(uuid.uuid4())
            _, verify_out = self._delegate_and_rate(
                checker,
                "qa.verify",
                {"brief": draft_out["brief"], "bullets": research_out["bullets"]},
                task_id=q_tid,
            )
            outcome = "success" if verify_out["passed"] else "failure"
            self.submit_rating(writer_task_id, writer["agent_id"], outcome)

            attempts.append(
                {
                    "writer_name": writer["name"],
                    "writer_id": writer["agent_id"],
                    "passed": verify_out["passed"],
                    "unsupported_claims": verify_out["unsupported_claims"],
                }
            )
            if verify_out["passed"]:
                final_brief = draft_out["brief"]
                final_verification = verify_out
                break

        return {
            "topic": topic,
            "researcher": researcher["name"],
            "checker": checker["name"],
            "attempts": attempts,
            "final_brief": final_brief,
            "verification": final_verification,
        }
