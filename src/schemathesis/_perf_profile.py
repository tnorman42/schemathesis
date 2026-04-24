"""Perf profiler for schemathesis collection-time hotspots.

Inert unless ``SCHEMATHESIS_PROFILE=1``. Each Python process writes
JSONL events to ``/tmp/schemathesis-profile-{pid}.jsonl``. Aggregated
offline by the consumer's analyzer script.

Temporary. Removed once the warm-path cache (targeting ``create_test``
in ``generation/hypothesis/builder.py``) lands and the profile data is
no longer load-bearing.

Downstream fork repo: github.com/tnorman42/schemathesis @ perf-cache-v1.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import contextmanager
from typing import Any, Iterator

PROFILE_ENABLED: bool = os.environ.get("SCHEMATHESIS_PROFILE") == "1"
_PROFILE_PATH: str = f"/tmp/schemathesis-profile-{os.getpid()}.jsonl"


def _emit(event_dict: dict[str, Any]) -> None:
    event_dict["pid"] = os.getpid()
    event_dict["t"] = time.time()
    try:
        with open(_PROFILE_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(event_dict, default=str) + "\n")
    except OSError:
        # Profiling must never break the test run
        pass


@contextmanager
def timer(label: str, **extra: Any) -> Iterator[None]:
    """Context manager: records wall + CPU ms spent in the block."""
    if not PROFILE_ENABLED:
        yield
        return
    start_wall = time.perf_counter()
    start_cpu = time.process_time()
    try:
        yield
    finally:
        wall_ms = (time.perf_counter() - start_wall) * 1000.0
        cpu_ms = (time.process_time() - start_cpu) * 1000.0
        _emit({"kind": "timer", "label": label, "wall_ms": wall_ms, "cpu_ms": cpu_ms, **extra})


def event(kind: str, **payload: Any) -> None:
    """Log a one-off event (no timing)."""
    if not PROFILE_ENABLED:
        return
    _emit({"kind": kind, **payload})


def schema_digest(obj: Any) -> str:
    """Stable 16-char SHA1 prefix of a JSON-serializable object.

    Used to measure cross-operation schema duplication (the dedup ratio
    that decides whether a `from_schema()`-boundary cache would pay for
    itself on the cold path).
    """
    if not PROFILE_ENABLED:
        return ""
    try:
        blob = json.dumps(obj, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha1(blob).hexdigest()[:16]
    except (TypeError, ValueError):
        return "unhashable"
