"""TTL response cache keyed by a hash of the full request payload."""
from __future__ import annotations

import hashlib
import json
import time


class ResponseCache:
    def __init__(self, ttl_seconds: int = 3600, max_entries: int = 1024,
                 clock=time.monotonic) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self.clock = clock
        self._entries: dict[str, tuple[float, dict]] = {}
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._entries)

    @staticmethod
    def key(payload: dict) -> str:
        # canonical JSON so key order never changes the hash
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, payload: dict) -> dict | None:
        k = self.key(payload)
        entry = self._entries.get(k)
        if entry is None:
            self.misses += 1
            return None
        stored_at, value = entry
        if self.clock() - stored_at > self.ttl:
            del self._entries[k]
            self.misses += 1
            return None
        self.hits += 1
        return value

    def put(self, payload: dict, response: dict) -> None:
        if len(self._entries) >= self.max_entries:
            self._make_room()
        self._entries[self.key(payload)] = (self.clock(), response)

    def _make_room(self) -> None:
        """Keep a long-running gateway bounded: drop expired entries first,
        then the oldest ones, until there is space for one more."""
        self.clear_expired()
        overflow = len(self._entries) - self.max_entries + 1
        if overflow > 0:
            oldest = sorted(self._entries.items(), key=lambda kv: kv[1][0])[:overflow]
            for key, _ in oldest:
                del self._entries[key]

    def clear_expired(self) -> int:
        now = self.clock()
        stale = [k for k, (t, _) in self._entries.items() if now - t > self.ttl]
        for k in stale:
            del self._entries[k]
        return len(stale)
