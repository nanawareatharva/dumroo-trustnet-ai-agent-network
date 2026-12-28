"""Unit & integration tests for crypto, ledger, trust engine, and Registry API."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from agents.base_agent import BaseAgent
from agents.coordinator_agent import CoordinatorAgent
from agents.fact_checker_agent import verify_brief_against_bullets
from registry.crypto import compute_agent_id, generate_keypair, sign_dict, verify_dict
from registry.db import get_conn, init_db
from registry.ledger import Ledger
from registry.main import create_app
from registry.trust import recompute_all_trust


def test_canonical_signing_and_tamper_detection() -> None:
    priv, pub = generate_keypair()
    payload_a = {"b": 2, "a": {"y": 10, "x": 20}, "msg": "hello"}
    payload_b = {"msg": "hello", "a": {"x": 20, "y": 10}, "b": 2}
    sig = sign_dict(payload_a, priv)
    assert verify_dict(payload_b, sig, pub) is True

    tampered = {**payload_b, "msg": "tampered"}
    assert verify_dict(tampered, sig, pub) is False


def test_ledger_hash_chain(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "events.jsonl")
    ledger.append("E1", {"x": 1})
    ledger.append("E2", {"x": 2})
    ok, count, err = ledger.verify_chain()
    assert ok is True
    assert count == 2
    assert err is None


def test_sybil_ring_capped_and_flagged(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    now = datetime.now(timezone.utc)

    with get_conn(db_path) as conn:
        # Honest agent with 6 verified external successes from 3 distinct honest raters
        for aid, name in [("honest_w", "HonestWriter"), ("h1", "H1"), ("h2", "H2"), ("h3", "H3")]:
            conn.execute(
                "INSERT INTO agents (agent_id, name, public_key, owner, skills_json, permissions_json, "
                "endpoint, card_json, status, registered_at, tasks_completed, trust_score) "
                "VALUES (?, ?, ?, 'team', '[]', '[]', 'http://localhost', '{}', 'active', ?, 6, 0.8)",
                (aid, name, f"pk-{aid}", now.isoformat()),
            )
        for idx, rater in enumerate(["h1", "h2", "h3", "h1", "h2", "h3"]):
            conn.execute(
                "INSERT INTO ratings (task_id, rater_id, ratee_id, outcome, rater_trust, created_at) "
                "VALUES (?, ?, 'honest_w', 'success', 0.8, ?)",
                (f"honest-t-{idx}", rater, (now - timedelta(minutes=idx)).isoformat()),
            )

        # 5 Sybil sockpuppets rating each other in a tight loop
        sybils = [f"sybil_{i}" for i in range(5)]
        for s in sybils:
            conn.execute(
                "INSERT INTO agents (agent_id, name, public_key, owner, skills_json, permissions_json, "
                "endpoint, card_json, status, registered_at, tasks_completed, trust_score) "
                "VALUES (?, ?, ?, 'attacker', '[]', '[]', 'http://localhost', '{}', 'probation', ?, 0, 0.5)",
                (s, s, f"pk-{s}", now.isoformat()),
            )
        t_idx = 0
        for rater in sybils:
            for ratee in sybils:
                if rater == ratee:
                    continue
                for _ in range(3):
                    conn.execute(
                        "INSERT INTO ratings (task_id, rater_id, ratee_id, outcome, rater_trust, created_at) "
                        "VALUES (?, ?, ?, 'success', 0.5, ?)",
                        (f"sybil-t-{t_idx}", rater, ratee, now.isoformat()),
                    )
                    t_idx += 1

        results = recompute_all_trust(conn, now)

    honest_score = results["honest_w"]["trust_score"]
    assert honest_score > 0.75
    for s in sybils:
        assert results[s]["suspect_ring"] is True
        assert results[s]["trust_score"] < honest_score
        assert results[s]["trust_score"] < 0.60


def test_registry_impersonation_and_provenance(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "reg.db",
        ledger_path=tmp_path / "events.jsonl",
        keys_dir=tmp_path / "keys",
    )
    client = TestClient(app)

    coord = BaseAgent("coord", "team", [], ["can_initiate_tasks"], 8010, keys_dir=tmp_path / "keys", ephemeral_keys=True)
    writer = BaseAgent(
        "writer",
        "team",
        [{"id": "content.draft", "name": "Draft", "description": "Drafts brief"}],
        ["can_accept_tasks"],
        8011,
        keys_dir=tmp_path / "keys",
        ephemeral_keys=True,
    )
    rogue = BaseAgent("rogue", "bad", [], ["can_accept_tasks"], 8012, keys_dir=tmp_path / "keys", ephemeral_keys=True)

    assert client.post("/registry/agents", json=coord.card).status_code == 200
    assert client.post("/registry/agents", json=writer.card).status_code == 200
    assert client.post("/registry/agents", json=rogue.card).status_code == 200

    # Rogue tries to impersonate coordinator
    spoofed = rogue.build_envelope(
        to_id=writer.agent_id,
        msg_type="task_request",
        task_id="task-spoof-1",
        payload={"skill_id": "content.draft"},
        from_override=coord.agent_id,
    )
    resp = client.post("/registry/inbox", json=spoofed)
    assert resp.status_code == 403
    assert resp.json()["detail"]["attributed_rogue_id"] == rogue.agent_id

    agents = {a["agent_id"]: a for a in client.get("/registry/agents").json()["agents"]}
    assert agents[coord.agent_id]["trust_score"] == 0.5
    assert agents[rogue.agent_id]["trust_score"] < 0.5

    # Legitimate task + rating -> Provenance Certificate
    req_env = coord.build_envelope(
        to_id=writer.agent_id,
        msg_type="task_request",
        task_id="task-real-1",
        payload={"skill_id": "content.draft"},
        deliver=False,
    )
    assert client.post("/registry/inbox", json=req_env).status_code == 200

    res_env = writer.build_envelope(
        to_id=coord.agent_id,
        msg_type="task_result",
        task_id="task-real-1",
        payload={"brief": "ok"},
    )
    assert client.post("/registry/inbox", json=res_env).status_code == 200

    rate_env = coord.build_envelope(
        to_id="registry",
        msg_type="rating",
        task_id="task-real-1",
        payload={"ratee": writer.agent_id, "outcome": "success"},
    )
    assert client.post("/registry/inbox", json=rate_env).status_code == 200

    prov = client.get("/registry/provenance").json()
    assert len(prov["certificates"]) == 1
    cert = prov["certificates"][0]
    assert verify_dict(
        {"task_id": cert["task_id"], "summary": cert["summary"], "issued_at": cert["issued_at"]},
        cert["signature"],
        prov["registry_public_key"],
    )


def test_coordinator_auto_redelegation_on_bad_work(tmp_path: Path) -> None:
    """Verify Coordinator automatically falls back to the next Writer when QA fails."""
    app = create_app(
        db_path=tmp_path / "reg.db",
        ledger_path=tmp_path / "events.jsonl",
        keys_dir=tmp_path / "keys",
    )
    client = TestClient(app)

    bullets = [
        {
            "id": "B1",
            "fact": "Ed25519 keypairs bind an agent_id to sha256(public_key).",
            "source": "fixture:test",
            "keywords": ["ed25519", "agent_id", "sha256"],
        }
    ]

    coord = CoordinatorAgent(name="coord-test", port=8200, keys_dir=tmp_path / "keys", ephemeral_keys=True)
    bad_writer = {
        "agent_id": "bad-writer-id",
        "name": "bad-writer-01",
        "brief": "Quantum bananas power orbital submarines on Mars [B99].",
    }
    good_writer = {
        "agent_id": "good-writer-id",
        "name": "writer-01",
        "brief": "Brief: Ed25519 keypairs bind an agent_id to sha256(public_key) [B1].",
    }

    ratings_submitted: list[tuple[str, str]] = []

    def fake_discover(skill_id: str, task_id: str | None = None) -> list[dict]:
        if skill_id == "research.gather":
            return [{"agent_id": "res-id", "name": "researcher-01"}]
        if skill_id == "content.draft":
            return [
                {"agent_id": bad_writer["agent_id"], "name": bad_writer["name"]},
                {"agent_id": good_writer["agent_id"], "name": good_writer["name"]},
            ]
        if skill_id == "qa.verify":
            return [{"agent_id": "qa-id", "name": "fact-checker-01"}]
        return []

    def fake_delegate(
        worker: dict,
        skill_id: str,
        payload: dict,
        rate_immediately: bool = True,
        task_id: str | None = None,
    ):
        if skill_id == "research.gather":
            return "t-res", {"title": "Brief", "bullets": bullets}
        if skill_id == "content.draft":
            if worker["agent_id"] == bad_writer["agent_id"]:
                return "t-bad", {"title": "Brief", "brief": bad_writer["brief"]}
            return "t-good", {"title": "Brief", "brief": good_writer["brief"]}
        if skill_id == "qa.verify":
            return "t-qa", verify_brief_against_bullets(payload["brief"], payload["bullets"])
        raise AssertionError(f"Unexpected skill: {skill_id}")

    coord.discover = fake_discover  # type: ignore[method-assign]
    coord._delegate_and_rate = fake_delegate  # type: ignore[method-assign]
    coord.submit_rating = lambda tid, rid, outcome: ratings_submitted.append((rid, outcome)) or {}  # type: ignore[method-assign]

    result = coord.run_pipeline(topic="agent-identity")
    assert len(result["attempts"]) == 2
    assert result["attempts"][0]["writer_name"] == "bad-writer-01"
    assert result["attempts"][0]["passed"] is False
    assert result["attempts"][1]["writer_name"] == "writer-01"
    assert result["attempts"][1]["passed"] is True
    assert result["final_brief"] == good_writer["brief"]
    assert ratings_submitted == [
        ("bad-writer-id", "failure"),
        ("good-writer-id", "success"),
    ]


def test_ledger_tamper_detection(tmp_path: Path) -> None:
    """Editing any line in the hash-chained JSONL ledger must break verify_chain()."""
    ledger_path = tmp_path / "events.jsonl"
    ledger = Ledger(ledger_path)
    ledger.append("EVENT_A", {"amount": 10})
    ledger.append("EVENT_B", {"amount": 20})
    ok, count, err = ledger.verify_chain()
    assert ok is True and count == 2 and err is None

    # Tamper with the first entry's payload without recomputing hashes
    lines = ledger_path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace('"amount": 10', '"amount": 9999')
    ledger_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok_after, _, err_after = ledger.verify_chain()
    assert ok_after is False
    assert err_after is not None


def test_replay_and_stale_timestamp_rejected(tmp_path: Path) -> None:
    """Duplicate nonces (409) and stale timestamps (400) must be rejected."""
    app = create_app(
        db_path=tmp_path / "reg.db",
        ledger_path=tmp_path / "events.jsonl",
        keys_dir=tmp_path / "keys",
    )
    client = TestClient(app)

    coord = BaseAgent("coord", "team", [], ["can_initiate_tasks"], 8210, keys_dir=tmp_path / "keys", ephemeral_keys=True)
    writer = BaseAgent(
        "writer",
        "team",
        [{"id": "content.draft", "name": "Draft", "description": "Drafts brief"}],
        ["can_accept_tasks"],
        8211,
        keys_dir=tmp_path / "keys",
        ephemeral_keys=True,
    )
    assert client.post("/registry/agents", json=coord.card).status_code == 200
    assert client.post("/registry/agents", json=writer.card).status_code == 200

    env = coord.build_envelope(
        to_id=writer.agent_id,
        msg_type="task_request",
        task_id="task-replay-1",
        payload={"skill_id": "content.draft"},
        deliver=False,
    )
    assert client.post("/registry/inbox", json=env).status_code == 200
    # Replaying the exact same envelope/nonce must be blocked
    assert client.post("/registry/inbox", json=env).status_code == 409

    # Stale timestamp (> 5 min old) must be rejected
    stale_env = coord.build_envelope(
        to_id=writer.agent_id,
        msg_type="task_request",
        task_id="task-stale-1",
        payload={"skill_id": "content.draft"},
        deliver=False,
    )
    stale_env["timestamp"] = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    stale_env["signature"] = sign_dict(stale_env, coord.private_key)
    assert client.post("/registry/inbox", json=stale_env).status_code == 400


def test_suspended_agent_blocked(tmp_path: Path) -> None:
    """Suspended agents must be blocked from relaying messages and excluded from discovery."""
    app = create_app(
        db_path=tmp_path / "reg.db",
        ledger_path=tmp_path / "events.jsonl",
        keys_dir=tmp_path / "keys",
    )
    client = TestClient(app)

    coord = BaseAgent("coord", "team", [], ["can_initiate_tasks"], 8220, keys_dir=tmp_path / "keys", ephemeral_keys=True)
    writer = BaseAgent(
        "writer",
        "team",
        [{"id": "content.draft", "name": "Draft", "description": "Drafts brief"}],
        ["can_accept_tasks"],
        8221,
        keys_dir=tmp_path / "keys",
        ephemeral_keys=True,
    )
    assert client.post("/registry/agents", json=coord.card).status_code == 200
    assert client.post("/registry/agents", json=writer.card).status_code == 200

    assert client.post(f"/console/suspend/{writer.agent_id}").status_code == 200

    # Excluded from discovery
    found = client.get("/registry/discover", params={"skill": "content.draft"}).json()["agents"]
    assert all(a["agent_id"] != writer.agent_id for a in found)

    # Cannot receive task requests
    env = coord.build_envelope(
        to_id=writer.agent_id,
        msg_type="task_request",
        task_id="task-to-suspended",
        payload={"skill_id": "content.draft"},
        deliver=False,
    )
    assert client.post("/registry/inbox", json=env).status_code == 403

    # Cannot send messages
    out_env = writer.build_envelope(
        to_id=coord.agent_id,
        msg_type="task_result",
        task_id="task-to-suspended",
        payload={"brief": "hi"},
    )
    assert client.post("/registry/inbox", json=out_env).status_code == 403


def test_unknown_key_impersonation_rejected_without_blaming_victim(tmp_path: Path) -> None:
    """An unregistered throwaway key spoofing a victim must be rejected with attributed_rogue_id=None."""
    app = create_app(
        db_path=tmp_path / "reg.db",
        ledger_path=tmp_path / "events.jsonl",
        keys_dir=tmp_path / "keys",
    )
    client = TestClient(app)

    victim = BaseAgent("victim", "team", [], ["can_initiate_tasks"], 8230, keys_dir=tmp_path / "keys", ephemeral_keys=True)
    target = BaseAgent(
        "target",
        "team",
        [{"id": "content.draft", "name": "Draft", "description": "Drafts brief"}],
        ["can_accept_tasks"],
        8231,
        keys_dir=tmp_path / "keys",
        ephemeral_keys=True,
    )
    unregistered = BaseAgent("ghost", "unknown", [], [], 8232, keys_dir=tmp_path / "keys", ephemeral_keys=True)

    assert client.post("/registry/agents", json=victim.card).status_code == 200
    assert client.post("/registry/agents", json=target.card).status_code == 200

    spoofed = unregistered.build_envelope(
        to_id=target.agent_id,
        msg_type="task_request",
        task_id="task-ghost-spoof",
        payload={"skill_id": "content.draft"},
        from_override=victim.agent_id,
    )
    resp = client.post("/registry/inbox", json=spoofed)
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "SIGNATURE_INVALID"
    assert resp.json()["detail"]["attributed_rogue_id"] is None

    agents = {a["agent_id"]: a for a in client.get("/registry/agents").json()["agents"]}
    assert agents[victim.agent_id]["trust_score"] == 0.5


