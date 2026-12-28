"""Append-only, hash-chained JSONL event log for tamper-evident auditing."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from canonicaljson import encode_canonical_json

DEFAULT_LEDGER_PATH = Path("data/events.jsonl")
GENESIS_HASH = "0" * 64


class Ledger:
    """Thread-safe append-only hash-chained JSONL ledger with optional live listeners."""

    def __init__(self, path: Path = DEFAULT_LEDGER_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._listeners: list[Callable[[dict[str, Any]], None]] = []

    def subscribe(self, callback: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def _last_state(self) -> tuple[int, str]:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return 0, GENESIS_HASH
        last_line = ""
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    last_line = stripped
        if not last_line:
            return 0, GENESIS_HASH
        entry = json.loads(last_line)
        return int(entry["seq"]), str(entry["hash"])

    @staticmethod
    def _hash_entry(body: dict[str, Any]) -> str:
        return hashlib.sha256(encode_canonical_json(body)).hexdigest()

    def append(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Append a new event linked to the previous hash."""
        with self._lock:
            last_seq, prev_hash = self._last_state()
            body = {
                "seq": last_seq + 1,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event_type": event_type,
                "payload": payload,
                "prev_hash": prev_hash,
            }
            entry = {**body, "hash": self._hash_entry(body)}
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                f.flush()
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(entry)
            except Exception:
                pass
        return entry

    def read_all(self) -> list[dict[str, Any]]:
        """Read all events from the ledger in order."""
        if not self.path.exists():
            return []
        events: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    events.append(json.loads(stripped))
        return events

    def verify_chain(self) -> tuple[bool, int, str | None]:
        """Verify hash-chain integrity across all entries."""
        expected_prev = GENESIS_HASH
        events = self.read_all()
        for idx, entry in enumerate(events, start=1):
            if entry.get("seq") != idx:
                return False, idx - 1, f"Sequence mismatch at entry {idx}"
            if entry.get("prev_hash") != expected_prev:
                return False, idx - 1, f"prev_hash mismatch at seq {idx}"
            body = {k: v for k, v in entry.items() if k != "hash"}
            computed = self._hash_entry(body)
            if entry.get("hash") != computed:
                return False, idx - 1, f"hash mismatch at seq {idx}"
            expected_prev = entry["hash"]
        return True, len(events), None
