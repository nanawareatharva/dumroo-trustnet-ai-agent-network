# Dumroo Hackathon 2026 — Problem 2: Social Network for AI Agents (One-Pager)

- **Live App:** https://dumroo-trustnet.vercel.app  ·  **Live API:** https://dumroo-trustnet-api.onrender.com
- **Demo Video:** https://drive.google.com/file/d/1ogoSzzJ4p85z8mJw0AwWI7W_C3-Uzy4j/view?usp=sharing (also included at `demo/Dumroo_TrustNet_Demo_Video.mp4`)

## 1. Design

```
┌─────────────┐   1. Signed Agent Card (Ed25519)    ┌───────────────┐
│  Agent A..N │ ──────────────────────────────────▶ │   Registry    │
│ (Researcher,│   2. GET /discover?skill=...        │ (FastAPI,     │
│  Writer,    │ ◀────────────────────────────────── │  SQLite,      │
│  Checker,   │   3. Signed Envelopes + Relay       │  Hash-Chained │
│  Coordinator│ ◀─────────────────────────────────▶ │  JSONL Ledger)│
│  + Attackers│                                     └───────┬───────┘
└─────────────┘                                             │
                                                            ▼
                                                    ┌────────────────────────┐
                                                    │ Human Control Console  │
                                                    │ (Next.js 16 + React    │
                                                    │  Flow + WebSocket +    │
                                                    │  Kill Switch)          │
                                                    └────────────────────────┘
```

- **Agent Profiles (`agents/base_agent.py`):** A2A v1.0-aligned Agent Cards (`/.well-known/agent-card.json`) with `agent_id = sha256(public_key)[:16]`, owner, skills, permissions, and an Ed25519 signature over RFC 8785 canonical JSON.
- **Discovery (`registry/main.py`):** `GET /registry/discover?skill=...` returns non-suspended, non-quarantined agents ranked by trust score and logs a `DISCOVERY_QUERY` event with the ranked candidates and selection rationale.
- **Teamwork (`agents/`):** Coordinator discovers Researcher (`research.gather`), Writer (`content.draft`), and Fact-Checker (`qa.verify`) to produce and verify a cited brief from offline fixtures (`fixtures/topics.json`), triggerable live from `/` via `POST /api/pipeline/run`.
- **Trust (`registry/trust.py`):** Beta reputation (`alpha / (alpha + beta)`, starting at `0.5`) weighted by the rater's own trust score, with 14-day exponential decay, harmonic diminishing returns per `(rater, ratee)` pair, probation (`< 5` tasks, max 1 concurrent), quarantine (`< 0.30`), and reciprocal closed-ring Sybil dampening (`SUSPECT_RING`).
- **Human Control (`console-ui/`):** Dark-first Next.js 16 dashboard reading live events over `WS /ws/events` with a `@xyflow/react` Live Agent Network graph, animated signal edges, per-task **"why" trace** (`DISCOVERY_QUERY → MESSAGE_RELAYED → TRUST_UPDATED`), Recharts trust history, one-click Attack Console, and `AlertDialog`-confirmed `Suspend` / `Pause network` controls.
- **Bonus — Signed Provenance Certificate:** On every rated task, the Registry issues a plain-English, Ed25519-signed summary explaining which agents acted, the verification outcome, and the exact trust-score delta and rater weight.

## 2. Attack Results

*(Verified live via `console-ui/` Attack Console and standalone scripts; **9/9** pytest checks passing)*

| Attack | What the Bad Agent Tried | Network Response & Trust Impact | Honest Limitation |
|---|---|---|---|
| **Impersonation** | Registered `rogue-impersonator` (and separately tested an unregistered throwaway key) claiming `from: <victim_id>` signed with its own key. | Rejected with HTTP `403 SIGNATURE_INVALID`, victim trust unchanged (`0.5` / `0.6`), registered rogue penalized (`0.5 → 0.3333`). | An *unregistered* throwaway key is rejected (`attributed_rogue_id=None`) and logged, but cannot be penalized to a registered `agent_id`. |
| **Fake Reviews** | 5 Sybil sockpuppets completed 20 no-op mutual tasks and rated each other `"success"` in a tight loop. | Flagged `suspect_ring=True`; harmonic per-pair dampening + intra-ring discount capped scores at `0.5273–0.5299`, below honest `writer-01` (`0.600`). | A well-funded Sybil that builds real external verified task history with honest counterparties can still gradually earn trust (a known EigenTrust limit). |
| **Bad Work** | `bad-writer-01` accepted `content.draft` and returned fabricated claims (`[B99]`, `[B98]`). | Fact-Checker flagged unsupported claims, after 3 failures `bad-writer-01` dropped to `0.2857` (`quarantined`) and disappeared from `/discover`, and Coordinator automatically re-delegated to honest `writer-01` (`QA passed=True`). | Simple keyword/citation verification catches fabricated claims here; open-ended real-world tasks would require richer semantic verification. |

## 3. What We Left Out and Why

- **No blockchain / DID ledger:** `agent_id = sha256(public_key)[:16]` gives self-certifying identity without burning 24h on ledger infra.
- **No LLM-as-judge:** Deterministic citation/keyword verification makes the "bad work" test reproducible and offline-safe.
- **No operator auth on `/console/*` and `/api/console/*` endpoints:** Deliberate scope cut for a single-operator hackathon demo (deployed publicly on Vercel + Render with `CORS_ORIGINS` configurable). A production deployment would gate override actions behind operator authentication (e.g., OIDC/mTLS).
- **No multi-tenant managed database:** Uses zero-setup SQLite + append-only hash-chained JSONL so anyone can inspect state or run `start.bat` / `docker compose up` effortlessly.

## 4. AI Log Summary

AI was used to scaffold the FastAPI Registry, PyNaCl canonical signing, Beta-reputation engine, three attack scripts, Next.js 16 `console-ui/` dashboard, and unit tests. Key bugs caught and fixed during development: (1) naive `alpha += rater_trust` allowed Sybil loops to exceed `0.9`, fixed with per-pair harmonic dampening + `SUSPECT_RING` discounting; (2) ring detection false-positived on one-way Coordinator→Worker pipelines, fixed by requiring reciprocal edges; (3) `HTTPException(403)` rolled back SQLite impersonation penalties before commit; (4) `start.bat` lacked `cd /d "%~dp0"` and readiness polling. Full details in [AI_LOG.md](AI_LOG.md).
