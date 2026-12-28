"""Registry FastAPI server: Agent Cards, discovery, signed message relay, and human controls."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from registry.crypto import compute_agent_id, generate_keypair, key_fingerprint, sign_dict, verify_dict
from registry.db import DEFAULT_DB_PATH, get_conn, init_db
from registry.ledger import DEFAULT_LEDGER_PATH, Ledger
from registry.trust import PROBATION_MIN_TASKS, compute_trust_details, recompute_all_trust

MAX_CLOCK_SKEW_SECONDS = 300
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ATTACK_SCRIPTS = {
    "impersonation": PROJECT_ROOT / "attacks" / "impersonation.py",
    "fake_reviews": PROJECT_ROOT / "attacks" / "fake_reviews.py",
    "bad_work": PROJECT_ROOT / "attacks" / "bad_work.py",
}


def _load_or_create_registry_keys(keys_dir: Path) -> tuple[str, str]:
    keys_dir.mkdir(parents=True, exist_ok=True)
    key_file = keys_dir / "registry.json"
    if key_file.exists():
        data = json.loads(key_file.read_text(encoding="utf-8"))
        return data["private_key"], data["public_key"]
    priv, pub = generate_keypair()
    key_file.write_text(json.dumps({"private_key": priv, "public_key": pub}, indent=2), encoding="utf-8")
    return priv, pub


def create_app(
    db_path: Path = DEFAULT_DB_PATH,
    ledger_path: Path = DEFAULT_LEDGER_PATH,
    keys_dir: Path = Path(os.getenv("AGENT_KEYS_DIR", "keys")),
) -> FastAPI:
    """Create and configure the Registry FastAPI application."""
    init_db(db_path)
    ledger = Ledger(ledger_path)
    reg_priv, reg_pub = _load_or_create_registry_keys(keys_dir)
    app = FastAPI(title="Dumroo AI Agent Network — Registry")
    cors_env = os.getenv("CORS_ORIGINS", "").strip()
    if cors_env == "*":
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    elif cors_env:
        origins = [o.strip() for o in cors_env.split(",") if o.strip()]
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    else:
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    attack_results: dict[str, dict[str, Any]] = {}
    attack_lock = threading.Lock()
    ws_clients: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []
    ws_lock = threading.Lock()

    def _broadcast_event(entry: dict[str, Any]) -> None:
        with ws_lock:
            targets = list(ws_clients)
        for loop, queue in targets:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, entry)
            except Exception:
                pass

    ledger.subscribe(_broadcast_event)

    @app.get("/")
    def root() -> dict[str, Any]:
        return {
            "service": "Dumroo TrustNet — AI Agent Network Registry",
            "status": "ok",
            "health": "/health",
            "docs": "/docs",
            "websocket": "/ws/events",
        }

    @app.get("/health")
    def health() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            paused_row = conn.execute(
                "SELECT value FROM network_state WHERE key = 'paused'"
            ).fetchone()
            paused = (paused_row["value"] == "true") if paused_row else False
        return {"status": "ok", "paused": paused, "registry_public_key": reg_pub}

    @app.post("/registry/agents")
    def register_agent(card: dict[str, Any]) -> dict[str, Any]:
        required = {"agent_id", "name", "public_key", "owner", "skills", "permissions", "endpoint", "signature"}
        missing = required - set(card.keys())
        if missing:
            raise HTTPException(status_code=400, detail=f"Missing card fields: {sorted(missing)}")

        expected_id = compute_agent_id(card["public_key"])
        if card["agent_id"] != expected_id:
            ledger.append("REGISTRATION_REJECTED", {"reason": "agent_id_mismatch", "claimed_id": card["agent_id"]})
            raise HTTPException(status_code=400, detail="agent_id does not match sha256(public_key)")

        if not verify_dict(card, card["signature"], card["public_key"]):
            ledger.append("REGISTRATION_REJECTED", {"reason": "invalid_signature", "agent_id": card["agent_id"]})
            raise HTTPException(status_code=403, detail="Invalid Agent Card signature")

        now_iso = datetime.now(timezone.utc).isoformat()
        with get_conn(db_path) as conn:
            existing = conn.execute("SELECT agent_id FROM agents WHERE agent_id = ?", (card["agent_id"],)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE agents SET name=?, owner=?, skills_json=?, permissions_json=?, endpoint=?, card_json=? "
                    "WHERE agent_id=?",
                    (
                        card["name"],
                        card["owner"],
                        json.dumps(card["skills"]),
                        json.dumps(card["permissions"]),
                        card["endpoint"],
                        json.dumps(card),
                        card["agent_id"],
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO agents (agent_id, name, public_key, owner, skills_json, permissions_json, "
                    "endpoint, card_json, status, suspect_ring, registered_at, tasks_completed, trust_score) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'probation', 0, ?, 0, 0.5)",
                    (
                        card["agent_id"],
                        card["name"],
                        card["public_key"],
                        card["owner"],
                        json.dumps(card["skills"]),
                        json.dumps(card["permissions"]),
                        card["endpoint"],
                        json.dumps(card),
                        now_iso,
                    ),
                )

        ledger.append(
            "AGENT_REGISTERED",
            {
                "agent_id": card["agent_id"],
                "name": card["name"],
                "owner": card["owner"],
                "skills": [s.get("id") for s in card["skills"]],
            },
        )
        return {"status": "registered", "agent_id": card["agent_id"]}

    @app.get("/registry/agents")
    def list_agents() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            rows = conn.execute(
                "SELECT agent_id, name, owner, skills_json, permissions_json, endpoint, "
                "status, suspect_ring, registered_at, tasks_completed, trust_score "
                "FROM agents ORDER BY trust_score DESC, registered_at ASC"
            ).fetchall()
        agents = []
        for r in rows:
            d = dict(r)
            d["skills"] = json.loads(d.pop("skills_json"))
            d["permissions"] = json.loads(d.pop("permissions_json"))
            d["suspect_ring"] = bool(d["suspect_ring"])
            agents.append(d)
        return {"agents": agents}

    @app.get("/registry/discover")
    def discover_agents(
        skill: str = Query(..., description="Required skill id"),
        requester: str | None = Query(None, description="Calling agent_id"),
        task_id: str | None = Query(None, description="Associated task_id"),
    ) -> dict[str, Any]:
        with get_conn(db_path) as conn:
            rows = conn.execute(
                "SELECT agent_id, name, owner, skills_json, endpoint, status, suspect_ring, "
                "registered_at, tasks_completed, trust_score "
                "FROM agents WHERE status IN ('active', 'probation') "
                "ORDER BY trust_score DESC, registered_at ASC"
            ).fetchall()

        matches = []
        for r in rows:
            skills = json.loads(r["skills_json"])
            if any(s.get("id") == skill for s in skills):
                matches.append(
                    {
                        "agent_id": r["agent_id"],
                        "name": r["name"],
                        "owner": r["owner"],
                        "endpoint": r["endpoint"],
                        "status": r["status"],
                        "suspect_ring": bool(r["suspect_ring"]),
                        "tasks_completed": r["tasks_completed"],
                        "trust_score": r["trust_score"],
                        "skills": skills,
                    }
                )

        if requester or task_id:
            ledger.append(
                "DISCOVERY_QUERY",
                {
                    "skill": skill,
                    "requester": requester,
                    "task_id": task_id,
                    "candidate_count": len(matches),
                    "candidates": [
                        {"agent_id": m["agent_id"], "name": m["name"], "trust_score": m["trust_score"]}
                        for m in matches[:5]
                    ],
                    "selected": matches[0]["agent_id"] if matches else None,
                    "selected_name": matches[0]["name"] if matches else None,
                    "verified": True,
                },
            )
        return {"skill": skill, "agents": matches}

    @app.post("/registry/inbox")
    def relay_message(envelope: dict[str, Any]) -> dict[str, Any]:
        required = {"msg_id", "from", "to", "type", "task_id", "payload", "timestamp", "nonce", "signature"}
        missing = required - set(envelope.keys())
        if missing:
            raise HTTPException(status_code=400, detail=f"Missing envelope fields: {sorted(missing)}")

        now = datetime.now(timezone.utc)
        try:
            msg_dt = datetime.fromisoformat(envelope["timestamp"])
            if msg_dt.tzinfo is None:
                msg_dt = msg_dt.replace(tzinfo=timezone.utc)
            if abs((now - msg_dt).total_seconds()) > MAX_CLOCK_SKEW_SECONDS:
                raise HTTPException(status_code=400, detail="Stale or future timestamp")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timestamp format")

        with get_conn(db_path) as conn:
            # 1. Pause check for new tasks
            paused_row = conn.execute("SELECT value FROM network_state WHERE key = 'paused'").fetchone()
            if paused_row and paused_row["value"] == "true" and envelope["type"] == "task_request":
                raise HTTPException(status_code=503, detail="Network is paused by human operator")

            # 2. Replay protection
            if conn.execute("SELECT 1 FROM seen_nonces WHERE nonce = ?", (envelope["nonce"],)).fetchone():
                ledger.append("REPLAY_REJECTED", {"from": envelope["from"], "nonce": envelope["nonce"]})
                raise HTTPException(status_code=409, detail="Duplicate nonce (replay rejected)")

            # 3. Sender lookup & suspension check
            sender = conn.execute("SELECT * FROM agents WHERE agent_id = ?", (envelope["from"],)).fetchone()
            if not sender:
                ledger.append("SIGNATURE_INVALID", {"reason": "unknown_sender", "from": envelope["from"]})
                raise HTTPException(status_code=403, detail="Unknown sender agent_id")
            if sender["status"] == "suspended":
                ledger.append("BLOCKED_SUSPENDED", {"agent_id": sender["agent_id"], "msg_id": envelope["msg_id"]})
                raise HTTPException(status_code=403, detail="Sender agent is suspended")

            # 4. Verify signature against registered public key for claimed 'from'
            if not verify_dict(envelope, envelope["signature"], sender["public_key"]):
                # Check if another registered rogue agent actually signed this spoofed message
                rogue_id: str | None = None
                for other in conn.execute("SELECT agent_id, public_key FROM agents").fetchall():
                    if verify_dict(envelope, envelope["signature"], other["public_key"]):
                        rogue_id = other["agent_id"]
                        break

                if rogue_id:
                    # Penalize the rogue agent for impersonation attempt
                    conn.execute(
                        "INSERT INTO ratings (task_id, rater_id, ratee_id, outcome, rater_trust, created_at) "
                        "VALUES (?, 'registry', ?, 'failure', 1.0, ?)",
                        (f"impersonation-{uuid.uuid4().hex[:12]}", rogue_id, now.isoformat()),
                    )
                    recompute_all_trust(conn, now)
                    conn.commit()

                ledger.append(
                    "SIGNATURE_INVALID",
                    {
                        "claimed_from": envelope["from"],
                        "to": envelope["to"],
                        "task_id": envelope.get("task_id"),
                        "msg_id": envelope["msg_id"],
                        "attributed_rogue_id": rogue_id,
                        "victim_trust_unchanged": sender["trust_score"],
                        "verified": False,
                        "envelope": {**envelope, "verified": False},
                    },
                )
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error": "SIGNATURE_INVALID",
                        "claimed_from": envelope["from"],
                        "attributed_rogue_id": rogue_id,
                    },
                )

            # Record nonce only after signature succeeds
            conn.execute("INSERT INTO seen_nonces (nonce, seen_at) VALUES (?, ?)", (envelope["nonce"], now.isoformat()))

            # 5. Recipient lookup (except registry-targeted ratings)
            recipient = None
            if envelope["to"] != "registry":
                recipient = conn.execute("SELECT * FROM agents WHERE agent_id = ?", (envelope["to"],)).fetchone()
                if not recipient:
                    raise HTTPException(status_code=404, detail="Recipient agent_id not found")
                if recipient["status"] == "suspended":
                    raise HTTPException(status_code=403, detail="Recipient agent is suspended")

            msg_type = envelope["type"]
            task_id = envelope["task_id"]

            if msg_type == "task_request":
                # Probation concurrency limit
                if recipient and int(recipient["tasks_completed"]) < PROBATION_MIN_TASKS:
                    in_flight = conn.execute(
                        "SELECT COUNT(*) AS c FROM tasks WHERE worker_id = ? AND status = 'in_progress'",
                        (recipient["agent_id"],),
                    ).fetchone()["c"]
                    if in_flight >= 1:
                        raise HTTPException(status_code=429, detail="Probation agent limited to 1 concurrent task")

                skill_id = envelope["payload"].get("skill_id", "unknown")
                conn.execute(
                    "INSERT OR REPLACE INTO tasks (task_id, requester_id, worker_id, skill_id, status, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, 'in_progress', ?, ?)",
                    (task_id, sender["agent_id"], envelope["to"], skill_id, now.isoformat(), now.isoformat()),
                )

            elif msg_type == "task_result":
                conn.execute(
                    "UPDATE tasks SET status = 'completed', updated_at = ? WHERE task_id = ?",
                    (now.isoformat(), task_id),
                )

            elif msg_type == "rating":
                rating_outcome = envelope["payload"].get("outcome")
                ratee_id = envelope["payload"].get("ratee")
                if rating_outcome not in ("success", "failure") or not ratee_id:
                    raise HTTPException(status_code=400, detail="Invalid rating payload")

                task_row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
                if not task_row:
                    raise HTTPException(status_code=404, detail="Referenced task_id does not exist")
                if task_row["requester_id"] != sender["agent_id"] or task_row["worker_id"] != ratee_id:
                    raise HTTPException(status_code=403, detail="Rater/ratee must match task counterparties")
                if conn.execute("SELECT 1 FROM ratings WHERE task_id = ?", (task_id,)).fetchone():
                    raise HTTPException(status_code=409, detail="Task already rated")

                ratee_before = conn.execute(
                    "SELECT name, trust_score FROM agents WHERE agent_id = ?", (ratee_id,)
                ).fetchone()
                old_score = float(ratee_before["trust_score"]) if ratee_before else 0.5

                conn.execute(
                    "INSERT INTO ratings (task_id, rater_id, ratee_id, outcome, rater_trust, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (task_id, sender["agent_id"], ratee_id, rating_outcome, float(sender["trust_score"]), now.isoformat()),
                )
                if rating_outcome == "success":
                    conn.execute(
                        "UPDATE agents SET tasks_completed = tasks_completed + 1 WHERE agent_id = ?",
                        (ratee_id,),
                    )

                updated = recompute_all_trust(conn, now)
                new_score = updated.get(ratee_id, {}).get("trust_score", old_score)

                # Bonus: Signed Provenance Certificate
                cert_summary = (
                    f"Task {task_id[:8]}: {ratee_before['name'] if ratee_before else ratee_id} "
                    f"({task_row['skill_id']}) for {sender['name']} — outcome={rating_outcome}. "
                    f"Trust updated {old_score:.4f} -> {new_score:.4f} "
                    f"(weighted by rater trust {float(sender['trust_score']):.4f})."
                )
                cert_body = {"task_id": task_id, "summary": cert_summary, "issued_at": now.isoformat()}
                cert_sig = sign_dict(cert_body, reg_priv)
                conn.execute(
                    "INSERT OR REPLACE INTO provenance_certificates (task_id, summary, issued_at, signature) "
                    "VALUES (?, ?, ?, ?)",
                    (task_id, cert_summary, now.isoformat(), cert_sig),
                )
                ledger.append(
                    "TRUST_UPDATED",
                    {
                        "task_id": task_id,
                        "rater": sender["agent_id"],
                        "ratee": ratee_id,
                        "outcome": rating_outcome,
                        "old_score": old_score,
                        "new_score": new_score,
                        "suspect_ring": updated.get(ratee_id, {}).get("suspect_ring", False),
                    },
                )

            ledger.append(
                "MESSAGE_RELAYED",
                {
                    "msg_id": envelope["msg_id"],
                    "from": sender["agent_id"],
                    "to": envelope["to"],
                    "type": msg_type,
                    "task_id": task_id,
                    "verified": True,
                    "envelope": {**envelope, "verified": True},
                },
            )

        # Forward to recipient HTTP endpoint if deliver flag is set (default True for task_request)
        if recipient and envelope["type"] == "task_request" and envelope.get("deliver", True):
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(recipient["endpoint"], json=envelope)
                    resp.raise_for_status()
                    data = resp.json()
                    if "reply" in data:
                        # Log the worker's signed task_result back through the registry
                        relay_message(data["reply"])
                    return {"status": "relayed", "recipient_response": data}
            except httpx.HTTPError as exc:
                raise HTTPException(status_code=502, detail=f"Failed to deliver to recipient: {exc}")

        return {"status": "relayed", "msg_id": envelope["msg_id"]}

    @app.get("/registry/events")
    def get_events() -> dict[str, Any]:
        ok, count, err = ledger.verify_chain()
        return {"chain_valid": ok, "count": count, "error": err, "events": ledger.read_all()}

    @app.get("/registry/provenance")
    def get_provenance() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            rows = conn.execute(
                "SELECT task_id, summary, issued_at, signature FROM provenance_certificates ORDER BY issued_at DESC"
            ).fetchall()
        return {"certificates": [dict(r) for r in rows], "registry_public_key": reg_pub}

    @app.post("/console/suspend/{agent_id}")
    def suspend_agent(agent_id: str) -> dict[str, Any]:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT agent_id FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agent not found")
            conn.execute("UPDATE agents SET status = 'suspended' WHERE agent_id = ?", (agent_id,))
        action = {"action": "SUSPEND", "agent_id": agent_id, "timestamp": datetime.now(timezone.utc).isoformat()}
        action["signature"] = sign_dict(action, reg_priv)
        ledger.append("CONSOLE_ACTION", action)
        return {"status": "suspended", "agent_id": agent_id}

    @app.post("/console/resume/{agent_id}")
    def resume_agent(agent_id: str) -> dict[str, Any]:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT agent_id FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agent not found")
            conn.execute("UPDATE agents SET status = 'probation' WHERE agent_id = ?", (agent_id,))
            recompute_all_trust(conn)
        action = {"action": "RESUME", "agent_id": agent_id, "timestamp": datetime.now(timezone.utc).isoformat()}
        action["signature"] = sign_dict(action, reg_priv)
        ledger.append("CONSOLE_ACTION", action)
        return {"status": "resumed", "agent_id": agent_id}

    @app.post("/console/pause")
    def pause_network() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            conn.execute("INSERT OR REPLACE INTO network_state (key, value) VALUES ('paused', 'true')")
        action = {"action": "PAUSE_ALL", "timestamp": datetime.now(timezone.utc).isoformat()}
        action["signature"] = sign_dict(action, reg_priv)
        ledger.append("CONSOLE_ACTION", action)
        return {"paused": True}

    @app.post("/console/unpause")
    def unpause_network() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            conn.execute("INSERT OR REPLACE INTO network_state (key, value) VALUES ('paused', 'false')")
        action = {"action": "UNPAUSE_ALL", "timestamp": datetime.now(timezone.utc).isoformat()}
        action["signature"] = sign_dict(action, reg_priv)
        ledger.append("CONSOLE_ACTION", action)
        return {"paused": False}

    # ------------------------------------------------------------------
    # Frontend API & WebSocket endpoints (per antigravity-frontend-spec §5)
    # ------------------------------------------------------------------

    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        await websocket.accept()
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        entry = (loop, queue)
        with ws_lock:
            ws_clients.append(entry)
        try:
            with get_conn(db_path) as conn:
                paused_row = conn.execute("SELECT value FROM network_state WHERE key = 'paused'").fetchone()
                paused = (paused_row["value"] == "true") if paused_row else False
            ok, count, _ = ledger.verify_chain()
            await websocket.send_json(
                {"type": "hello", "paused": paused, "chain_valid": ok, "count": count}
            )
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            pass
        finally:
            with ws_lock:
                if entry in ws_clients:
                    ws_clients.remove(entry)

    def _serialize_agents(conn: Any) -> list[dict[str, Any]]:
        states, _ = compute_trust_details(conn)
        rows = conn.execute(
            "SELECT agent_id, name, public_key, owner, skills_json, permissions_json, endpoint, "
            "card_json, status, suspect_ring, registered_at, tasks_completed, trust_score "
            "FROM agents ORDER BY trust_score DESC, registered_at ASC"
        ).fetchall()
        agents_out = []
        for r in rows:
            st = states.get(r["agent_id"], {})
            agents_out.append(
                {
                    "agent_id": r["agent_id"],
                    "name": r["name"],
                    "public_key": r["public_key"],
                    "owner": r["owner"],
                    "skills": json.loads(r["skills_json"]),
                    "permissions": json.loads(r["permissions_json"]),
                    "endpoint": r["endpoint"],
                    "status": r["status"],
                    "suspect_ring": bool(r["suspect_ring"]),
                    "registered_at": r["registered_at"],
                    "tasks_completed": r["tasks_completed"],
                    "trust_score": r["trust_score"],
                    "score": st.get("score", r["trust_score"]),
                    "alpha": st.get("alpha", 1.0),
                    "beta": st.get("beta", 1.0),
                }
            )
        return agents_out

    @app.get("/api/overview")
    def api_overview() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            paused_row = conn.execute("SELECT value FROM network_state WHERE key = 'paused'").fetchone()
            paused = (paused_row["value"] == "true") if paused_row else False
            agents_out = _serialize_agents(conn)
            tasks_completed = conn.execute(
                "SELECT COUNT(*) AS c FROM tasks WHERE status = 'completed'"
            ).fetchone()["c"]
        ok, count, err = ledger.verify_chain()
        avg_trust = (
            round(sum(a["trust_score"] for a in agents_out) / len(agents_out), 4)
            if agents_out
            else 0.5
        )
        events = ledger.read_all()
        survived_set = set()
        if any(e.get("event_type") == "SIGNATURE_INVALID" for e in events):
            survived_set.add("impersonation")
        if any(a.get("suspect_ring") for a in agents_out):
            survived_set.add("fake_reviews")
        if any(a.get("status") == "quarantined" for a in agents_out):
            survived_set.add("bad_work")
        with attack_lock:
            recent_attacks = dict(attack_results)
        return {
            "paused": paused,
            "chain_valid": ok,
            "chain_error": err,
            "event_count": count,
            "active_agents": sum(1 for a in agents_out if a["status"] in ("active", "probation")),
            "total_agents": len(agents_out),
            "tasks_completed": tasks_completed,
            "attacks_survived": len(survived_set),
            "survived_list": sorted(survived_set),
            "network_trust_avg": avg_trust,
            "attack_results": recent_attacks,
        }

    @app.get("/api/agents")
    def api_agents() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            return {"agents": _serialize_agents(conn)}

    @app.get("/api/agents/{agent_id}")
    def api_agent_detail(agent_id: str) -> dict[str, Any]:
        with get_conn(db_path) as conn:
            row = conn.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agent not found")
            states, history = compute_trust_details(conn)
            task_rows = conn.execute(
                "SELECT task_id, requester_id, worker_id, skill_id, status, created_at, updated_at "
                "FROM tasks WHERE requester_id = ? OR worker_id = ? ORDER BY created_at DESC LIMIT 50",
                (agent_id, agent_id),
            ).fetchall()
            card = json.loads(row["card_json"])
            return {
                "card": card,
                "trust": {
                    "agent_id": agent_id,
                    "score": row["trust_score"],
                    "status": row["status"],
                    "suspect_ring": bool(row["suspect_ring"]),
                    "tasks_completed": row["tasks_completed"],
                    "alpha": states.get(agent_id, {}).get("alpha", 1.0),
                    "beta": states.get(agent_id, {}).get("beta", 1.0),
                },
                "trust_history": history.get(agent_id, []),
                "tasks": [dict(t) for t in task_rows],
            }

    @app.get("/api/tasks")
    def api_tasks() -> dict[str, Any]:
        with get_conn(db_path) as conn:
            rows = conn.execute(
                "SELECT t.task_id, t.requester_id, t.worker_id, t.skill_id, t.status, t.created_at, t.updated_at, "
                "r.outcome AS rating_outcome, c.summary AS certificate_summary "
                "FROM tasks t "
                "LEFT JOIN ratings r ON t.task_id = r.task_id "
                "LEFT JOIN provenance_certificates c ON t.task_id = c.task_id "
                "ORDER BY t.created_at DESC LIMIT 100"
            ).fetchall()
            agents_map = {
                a["agent_id"]: a["name"]
                for a in conn.execute("SELECT agent_id, name FROM agents").fetchall()
            }
        tasks_out = []
        for row in rows:
            d = dict(row)
            d["requester_name"] = agents_map.get(d["requester_id"], d["requester_id"][:10])
            d["worker_name"] = agents_map.get(d["worker_id"], d["worker_id"][:10])
            tasks_out.append(d)
        return {"tasks": tasks_out}

    @app.get("/api/tasks/{task_id}/trace")
    def api_task_trace(task_id: str) -> dict[str, Any]:
        events = ledger.read_all()
        steps = []
        for ev in events:
            payload = ev.get("payload") or {}
            if not isinstance(payload, dict):
                continue
            if payload.get("task_id") == task_id or (
                isinstance(payload.get("envelope"), dict) and payload["envelope"].get("task_id") == task_id
            ):
                verified = bool(payload.get("verified", ev.get("event_type") != "SIGNATURE_INVALID"))
                steps.append(
                    {
                        "seq": ev["seq"],
                        "timestamp": ev["timestamp"],
                        "event_type": ev["event_type"],
                        "verified": verified,
                        "prev_hash": ev["prev_hash"],
                        "hash": ev["hash"],
                        "payload": payload,
                        "envelope": payload.get("envelope"),
                    }
                )
        with get_conn(db_path) as conn:
            task_row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            cert_row = conn.execute(
                "SELECT task_id, summary, issued_at, signature FROM provenance_certificates WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            agents_map = {
                a["agent_id"]: a["name"]
                for a in conn.execute("SELECT agent_id, name FROM agents").fetchall()
            }
        if not task_row and not steps:
            raise HTTPException(status_code=404, detail="Task not found")
        return {
            "task_id": task_id,
            "task": dict(task_row) if task_row else None,
            "agents_map": agents_map,
            "certificate": dict(cert_row) if cert_row else None,
            "registry_public_key": reg_pub,
            "steps": steps,
        }

    @app.get("/api/log")
    def api_log(
        after: int = Query(0, ge=0),
        type: str | None = Query(None),
        agent: str | None = Query(None),
        q: str | None = Query(None),
        limit: int = Query(300, ge=1, le=2000),
    ) -> dict[str, Any]:
        ok, count, err = ledger.verify_chain()
        events = ledger.read_all()
        filtered = []
        query_lc = q.lower() if q else None
        for ev in events:
            if ev["seq"] <= after:
                continue
            if type and type != "all" and ev.get("event_type") != type:
                continue
            payload_str = json.dumps(ev.get("payload", {}), ensure_ascii=False)
            if agent and agent != "all" and agent not in payload_str:
                continue
            if query_lc and query_lc not in ev.get("event_type", "").lower() and query_lc not in payload_str.lower():
                continue
            filtered.append(ev)
        return {
            "chain_valid": ok,
            "chain_error": err,
            "total": count,
            "events": filtered[-limit:],
        }

    def _run_attack_bg(name: str, run_id: str, before_snapshot: list[dict[str, Any]]) -> None:
        script = ATTACK_SCRIPTS[name]
        started_at = datetime.now(timezone.utc).isoformat()
        ledger.append("ATTACK_STARTED", {"attack": name, "run_id": run_id})
        local_port = os.getenv("PORT", "8000")
        try:
            proc = subprocess.run(
                [sys.executable, str(script), "--registry-url", f"http://127.0.0.1:{local_port}"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=90,
            )
            stdout = proc.stdout.strip()
            stderr = proc.stderr.strip()
            exit_code = proc.returncode
        except Exception as exc:
            stdout = ""
            stderr = str(exc)
            exit_code = -1

        with get_conn(db_path) as conn:
            after_snapshot = _serialize_agents(conn)

        before_map = {a["agent_id"]: a for a in before_snapshot}
        changes = []
        for a in after_snapshot:
            b = before_map.get(a["agent_id"])
            if not b:
                changes.append(
                    {
                        "agent_id": a["agent_id"],
                        "name": a["name"],
                        "before": 0.5,
                        "after": a["trust_score"],
                        "status": a["status"],
                        "suspect_ring": a["suspect_ring"],
                        "is_new": True,
                    }
                )
            elif (
                b["trust_score"] != a["trust_score"]
                or b["status"] != a["status"]
                or b["suspect_ring"] != a["suspect_ring"]
            ):
                changes.append(
                    {
                        "agent_id": a["agent_id"],
                        "name": a["name"],
                        "before": b["trust_score"],
                        "after": a["trust_score"],
                        "status": a["status"],
                        "suspect_ring": a["suspect_ring"],
                        "is_new": False,
                    }
                )

        result = {
            "attack": name,
            "run_id": run_id,
            "state": "completed" if exit_code == 0 else "failed",
            "exit_code": exit_code,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "stdout": stdout,
            "stderr": stderr,
            "changes": changes,
        }
        with attack_lock:
            attack_results[name] = result
        ledger.append(
            "ATTACK_COMPLETED",
            {
                "attack": name,
                "run_id": run_id,
                "exit_code": exit_code,
                "changes_count": len(changes),
                "summary": f"{name} finished (exit={exit_code}, {len(changes)} agents affected)",
            },
        )

    @app.get("/api/attacks/results")
    def api_attack_results() -> dict[str, Any]:
        with attack_lock:
            return {"results": dict(attack_results)}

    @app.post("/api/attacks/{name}/run")
    def api_run_attack(name: str) -> dict[str, Any]:
        if name not in ATTACK_SCRIPTS:
            raise HTTPException(status_code=404, detail=f"Unknown attack '{name}'")
        with get_conn(db_path) as conn:
            before_snapshot = _serialize_agents(conn)
        run_id = uuid.uuid4().hex[:10]
        with attack_lock:
            attack_results[name] = {
                "attack": name,
                "run_id": run_id,
                "state": "running",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "stdout": "",
                "stderr": "",
                "changes": [],
            }
        threading.Thread(
            target=_run_attack_bg,
            args=(name, run_id, before_snapshot),
            daemon=True,
        ).start()
        return {"status": "started", "attack": name, "run_id": run_id}

    @app.post("/api/console/suspend/{agent_id}")
    def api_suspend_agent(agent_id: str) -> dict[str, Any]:
        return suspend_agent(agent_id)

    @app.post("/api/console/resume/{agent_id}")
    def api_resume_agent(agent_id: str) -> dict[str, Any]:
        return resume_agent(agent_id)

    @app.post("/api/console/pause")
    def api_pause_network() -> dict[str, Any]:
        return pause_network()

    @app.post("/api/console/resume")
    def api_resume_network() -> dict[str, Any]:
        return unpause_network()

    @app.post("/api/pipeline/run")
    def api_run_pipeline(body: dict[str, Any] | None = None) -> dict[str, Any]:
        topic = (body or {}).get("topic", "agent-identity")
        with get_conn(db_path) as conn:
            paused_row = conn.execute("SELECT value FROM network_state WHERE key = 'paused'").fetchone()
            if paused_row and paused_row["value"] == "true":
                raise HTTPException(status_code=503, detail="Network is paused by human operator")
            coord_row = conn.execute(
                "SELECT endpoint FROM agents WHERE name LIKE 'coordinator%' AND status != 'suspended' "
                "ORDER BY registered_at ASC LIMIT 1"
            ).fetchone()
        if not coord_row:
            raise HTTPException(status_code=404, detail="No active Coordinator agent registered")

        run_endpoint = coord_row["endpoint"].rsplit("/inbox", 1)[0] + "/run"

        def _trigger() -> None:
            try:
                with httpx.Client(timeout=30.0) as client:
                    client.post(run_endpoint, json={"topic": topic})
            except Exception:
                pass

        threading.Thread(target=_trigger, daemon=True).start()
        return {"status": "started", "topic": topic}

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
