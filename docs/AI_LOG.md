# AI Usage Log

> Maintained continuously during development as required by the Dumroo Hackathon 2026 Problem 2 brief.

## What we used AI for
- Analyzing the problem statement, A2A v1.0 Agent Card spec, PyNaCl canonical JSON signing, and EigenTrust/Beta-reputation Sybil literature.
- Scaffolding the Phase 1 foundation: cryptographic utilities, SQLite schema, hash-chained JSONL ledger, and `BaseAgent`.
- Building the Next.js 16 `console-ui/` dashboard (`@xyflow/react` graph, Recharts trust history, shadcn/ui primitives, WebSocket event stream, Attack Console) and minimal FastAPI `/api/*` + `/ws/events` extensions.

## What it got wrong / had to be corrected
- **Beta-reputation Sybil math:** Initial plan (`alpha += rater_trust`) would have allowed 5 sockpuppets with default trust `0.5` to inflate each other to `> 0.9` in 20 loops. Corrected by adding per-`(rater, ratee)` diminishing returns/cap and intra-ring weight dampening when `SUSPECT_RING` is detected (with a minimum-rating-count guard so small legitimate teams aren't false-flagged).
- **Ring detection false positive on one-way pipelines:** First implementation of `detect_suspect_rings()` flagged an honest worker rated by 3 Coordinators because Coordinators had 0 incoming ratings. Fixed by requiring mutual/reciprocal edges (`>= 2` members both giving and receiving ratings inside the cluster).
- **SQLite rollback on HTTPException:** In `POST /registry/inbox`, raising `HTTPException(403)` inside the `with get_conn()` block rolled back the rogue agent's impersonation penalty before commit. Fixed by calling `conn.commit()` before raising.
- **Impersonation attribution:** Initial plan assumed TCP connection metadata could identify a spoofed sender's `agent_id`. Corrected so the Registry matches spoofed signatures against registered public keys to penalize known rogue agents, and otherwise rejects with `SIGNATURE_INVALID` + key fingerprint without touching the victim's score.
- **`start.bat` launch reliability:** Initial `start.bat` lacked `cd /d "%~dp0"` and readiness polling before opening Next.js. Fixed with explicit working directory handling and a `/health` readiness check.
- **Dashboard offline status:** Top bar showed `ACTIVE` even when the FastAPI backend was unreachable. Fixed to show `OFFLINE` and a clear startup banner until `/api/overview` or WebSocket responds.

## What we changed or rejected
- Rejected a full blockchain/DID ledger to stay within the 24-hour scope — used self-certifying Ed25519 keys (`agent_id = sha256(public_key)[:16]`) + hash-chained JSONL log instead (documented in `docs/ONE_PAGER.md`).
- Initially rejected a React frontend in favor of Streamlit, then intentionally upgraded to a Next.js 16 + `@xyflow/react` dashboard (`console-ui/`) to make live trust transitions, animated message edges, and attack results immediately legible for judges.
- Added replay protection (`seen_nonces` table + timestamp window) on top of the signed message envelope.
