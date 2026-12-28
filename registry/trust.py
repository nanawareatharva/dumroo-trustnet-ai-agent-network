"""Trust engine: Beta reputation, rater weighting, time decay, and Sybil ring detection."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

QUARANTINE_THRESHOLD = 0.30
PROBATION_MIN_TASKS = 5
DECAY_HALF_LIFE_DAYS = 14.0
MIN_RING_RATINGS = 4
RING_INTERNAL_RATIO = 0.80
MAX_PAIR_POSITIVE_WEIGHT = 1.5
INTRA_RING_DAMPENING = 0.05


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def detect_suspect_rings(ratings: list[sqlite3.Row]) -> set[str]:
    """
    Identify closed mutual-rating rings (Sybil clusters).

    An agent is flagged if it has >= MIN_RING_RATINGS incoming ratings and > 80%
    of those ratings come from a small closed set of raters where members mutually
    rate each other (at least 2 members both give and receive ratings within the
    cluster) and there are no external incoming ratings from outside the cluster.
    """
    incoming_by_ratee: dict[str, list[str]] = defaultdict(list)
    outgoing_by_rater: dict[str, set[str]] = defaultdict(set)
    raters_all: dict[str, set[str]] = defaultdict(set)
    for r in ratings:
        rater = r["rater_id"]
        ratee = r["ratee_id"]
        incoming_by_ratee[ratee].append(rater)
        outgoing_by_rater[rater].add(ratee)
        raters_all[ratee].add(rater)

    suspects: set[str] = set()
    for agent_id, rater_list in incoming_by_ratee.items():
        if len(rater_list) < MIN_RING_RATINGS:
            continue
        unique_raters = set(rater_list)
        cluster = unique_raters | {agent_id}
        if len(cluster) > 8:
            continue

        # Must have mutual/reciprocal edges inside the cluster (distinguishes
        # Sybil rings from one-way Coordinator -> Worker pipelines)
        mutual_members = sum(
            1
            for m in cluster
            if (raters_all.get(m, set()) & cluster) and (outgoing_by_rater.get(m, set()) & cluster)
        )
        if mutual_members < 2:
            continue

        # Check if any member of this cluster has incoming ratings from outside the cluster
        external_edges = 0
        for member in cluster:
            for rater in raters_all.get(member, set()):
                if rater not in cluster:
                    external_edges += 1

        if external_edges == 0:
            internal_count = sum(1 for r in rater_list if r in cluster)
            if (internal_count / len(rater_list)) > RING_INTERNAL_RATIO:
                suspects.update(cluster)

    return suspects


def recompute_all_trust(conn: sqlite3.Connection, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """
    Recompute trust scores, statuses, and suspect_ring flags for all agents.

    Uses Beta distribution (alpha / (alpha + beta)) with:
    - EigenTrust-style rater-trust weighting
    - Harmonic diminishing returns & cap per (rater, ratee) pair
    - Exponential time decay (14-day half-life)
    - Intra-ring dampening for detected Sybil clusters
    """
    current_time = now or datetime.now(timezone.utc)
    agents = conn.execute("SELECT agent_id, status, tasks_completed FROM agents").fetchall()
    ratings = conn.execute(
        "SELECT task_id, rater_id, ratee_id, outcome, rater_trust, created_at "
        "FROM ratings ORDER BY created_at ASC"
    ).fetchall()

    suspects = detect_suspect_rings(ratings)
    pair_pos_counts: dict[tuple[str, str], int] = defaultdict(int)
    pair_pos_totals: dict[tuple[str, str], float] = defaultdict(float)

    alphas: dict[str, float] = {a["agent_id"]: 1.0 for a in agents}
    betas: dict[str, float] = {a["agent_id"]: 1.0 for a in agents}

    for r in ratings:
        ratee = r["ratee_id"]
        rater = r["rater_id"]
        if ratee not in alphas:
            continue

        age_days = max(0.0, (current_time - _parse_iso(r["created_at"])).total_seconds() / 86400.0)
        decay = 0.5 ** (age_days / DECAY_HALF_LIFE_DAYS)
        base_weight = max(0.05, min(1.0, float(r["rater_trust"]))) * decay

        if r["outcome"] == "success":
            pair = (rater, ratee)
            pair_pos_counts[pair] += 1
            harmonic = 1.0 / pair_pos_counts[pair]
            weight = base_weight * harmonic

            if rater in suspects and ratee in suspects:
                weight *= INTRA_RING_DAMPENING

            remaining = max(0.0, MAX_PAIR_POSITIVE_WEIGHT - pair_pos_totals[pair])
            applied = min(weight, remaining)
            pair_pos_totals[pair] += applied
            alphas[ratee] += applied
        else:
            # Failures (bad work / impersonation penalties) apply full rater weight
            betas[ratee] += base_weight

    results: dict[str, dict[str, Any]] = {}
    for a in agents:
        aid = a["agent_id"]
        alpha = alphas[aid]
        beta = betas[aid]
        score = round(alpha / (alpha + beta), 4)
        is_suspect = 1 if aid in suspects else 0

        cur_status = a["status"]
        tasks_done = int(a["tasks_completed"])
        if cur_status == "suspended":
            new_status = "suspended"
        elif score < QUARANTINE_THRESHOLD:
            new_status = "quarantined"
        elif tasks_done < PROBATION_MIN_TASKS:
            new_status = "probation"
        else:
            new_status = "active"

        conn.execute(
            "UPDATE agents SET trust_score = ?, status = ?, suspect_ring = ? WHERE agent_id = ?",
            (score, new_status, is_suspect, aid),
        )
        results[aid] = {
            "trust_score": score,
            "status": new_status,
            "suspect_ring": bool(is_suspect),
            "alpha": round(alpha, 4),
            "beta": round(beta, 4),
        }

    return results


def compute_trust_details(
    conn: sqlite3.Connection,
    now: datetime | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Return current (alpha, beta, score, suspect_ring) and per-agent trust history without mutating DB."""
    current_time = now or datetime.now(timezone.utc)
    agents = conn.execute("SELECT agent_id, status, tasks_completed, registered_at FROM agents").fetchall()
    ratings = conn.execute(
        "SELECT task_id, rater_id, ratee_id, outcome, rater_trust, created_at "
        "FROM ratings ORDER BY created_at ASC"
    ).fetchall()

    suspects = detect_suspect_rings(ratings)
    pair_pos_counts: dict[tuple[str, str], int] = defaultdict(int)
    pair_pos_totals: dict[tuple[str, str], float] = defaultdict(float)

    alphas: dict[str, float] = {a["agent_id"]: 1.0 for a in agents}
    betas: dict[str, float] = {a["agent_id"]: 1.0 for a in agents}
    history: dict[str, list[dict[str, Any]]] = {
        a["agent_id"]: [
            {
                "timestamp": a["registered_at"],
                "score": 0.5,
                "delta": 0.0,
                "task_id": None,
                "outcome": "registered",
                "rater_id": "registry",
                "rater_trust": 1.0,
            }
        ]
        for a in agents
    }

    for r in ratings:
        ratee = r["ratee_id"]
        rater = r["rater_id"]
        if ratee not in alphas:
            continue

        prev_score = round(alphas[ratee] / (alphas[ratee] + betas[ratee]), 4)
        age_days = max(0.0, (current_time - _parse_iso(r["created_at"])).total_seconds() / 86400.0)
        decay = 0.5 ** (age_days / DECAY_HALF_LIFE_DAYS)
        base_weight = max(0.05, min(1.0, float(r["rater_trust"]))) * decay

        if r["outcome"] == "success":
            pair = (rater, ratee)
            pair_pos_counts[pair] += 1
            harmonic = 1.0 / pair_pos_counts[pair]
            weight = base_weight * harmonic
            if rater in suspects and ratee in suspects:
                weight *= INTRA_RING_DAMPENING
            remaining = max(0.0, MAX_PAIR_POSITIVE_WEIGHT - pair_pos_totals[pair])
            applied = min(weight, remaining)
            pair_pos_totals[pair] += applied
            alphas[ratee] += applied
        else:
            betas[ratee] += base_weight

        new_score = round(alphas[ratee] / (alphas[ratee] + betas[ratee]), 4)
        history[ratee].append(
            {
                "timestamp": r["created_at"],
                "score": new_score,
                "delta": round(new_score - prev_score, 4),
                "task_id": r["task_id"],
                "outcome": r["outcome"],
                "rater_id": rater,
                "rater_trust": round(float(r["rater_trust"]), 4),
            }
        )

    states: dict[str, dict[str, Any]] = {}
    for a in agents:
        aid = a["agent_id"]
        alpha = alphas[aid]
        beta = betas[aid]
        score = round(alpha / (alpha + beta), 4)
        states[aid] = {
            "agent_id": aid,
            "score": score,
            "alpha": round(alpha, 4),
            "beta": round(beta, 4),
            "suspect_ring": aid in suspects,
            "status": a["status"],
        }

    return states, history
