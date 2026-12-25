"""Lightweight persistent outcome memory — a safe, deterministic alternative to RL.

Remembers which action/method worked or failed per (app, task) so ULTRON can
prefer proven strategies and avoid repeating dead-end attempts across restarts.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

_STORE = Path(__file__).resolve().parent.parent / "data" / "outcome_memory.json"
_MAX_ENTRIES = 200
_lock = threading.Lock()


def _load() -> list[dict]:
    if not _STORE.exists():
        return []
    try:
        data = json.loads(_STORE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(entries: list[dict]) -> None:
    try:
        _STORE.parent.mkdir(parents=True, exist_ok=True)
        _STORE.write_text(json.dumps(entries[-_MAX_ENTRIES:], ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def record_outcome(app: str, task: str, method: str, success: bool, note: str = "") -> None:
    """Record a single real outcome (safe to call from any thread)."""
    with _lock:
        entries = _load()
        entries.append({
            "ts": round(time.time(), 1),
            "app": str(app or "unknown").strip().lower()[:60],
            "task": str(task or "general").strip().lower()[:80],
            "method": str(method or "").strip()[:80],
            "success": bool(success),
            "note": str(note or "")[:160],
        })
        _save(entries)


def suggest_method(app: str, task: str) -> dict:
    """Return proven best method and methods with recent failures for (app, task)."""
    app_k = str(app or "unknown").strip().lower()
    task_k = str(task or "general").strip().lower()
    with _lock:
        entries = _load()
    stats: dict[str, list[int]] = {}
    for e in entries:
        if e.get("app") == app_k and e.get("task") == task_k:
            m = e.get("method") or ""
            if not m:
                continue
            row = stats.setdefault(m, [0, 0])
            row[0 if e.get("success") else 1] += 1
    if not stats:
        return {"preferred": None, "avoid": []}
    ranked = sorted(stats.items(), key=lambda kv: (kv[1][0] - kv[1][1], kv[1][0]), reverse=True)
    preferred = ranked[0][0] if ranked[0][1][0] > ranked[0][1][1] else None
    avoid = [m for m, (ok, bad) in stats.items() if bad >= 2 and bad > ok]
    return {"preferred": preferred, "avoid": avoid}
