"""
In-memory cache with TTL support.
Drop-in replacement for Redis in MVP; same interface.
"""
import time
from typing import Any, Optional, Dict


class MemoryCache:
    """Thread-safe-ish in-memory cache with per-key TTL."""

    def __init__(self):
        self._store: Dict[str, dict] = {}

    def set(self, key: str, value: Any, ttl: int = 30) -> None:
        """Store a value with a TTL in seconds."""
        self._store[key] = {
            "value": value,
            "expires_at": time.time() + ttl,
        }

    def get(self, key: str) -> Optional[Any]:
        """Get a value if it exists and hasn't expired."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() > entry["expires_at"]:
            del self._store[key]
            return None
        return entry["value"]

    def get_all(self, prefix: str = "") -> Dict[str, Any]:
        """Get all non-expired entries matching an optional prefix."""
        now = time.time()
        result = {}
        expired_keys = []
        for key, entry in self._store.items():
            if now > entry["expires_at"]:
                expired_keys.append(key)
                continue
            if key.startswith(prefix):
                result[key] = entry["value"]
        for k in expired_keys:
            del self._store[k]
        return result

    def clear(self) -> None:
        self._store.clear()


# Singleton
cache = MemoryCache()
