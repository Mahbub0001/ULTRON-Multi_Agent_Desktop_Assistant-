"""
Structured observability & audit logging for ULTRON.

Writes append-only JSONL events to `data/audit/events.jsonl` while keeping an
in-memory ring buffer for fast filtering, KPI calculation, and live WebSocket
streaming in the React dashboard.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Callable, Optional


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


AUDIT_FILE = _base_dir() / "data" / "audit" / "events.jsonl"
_MAX_MEMORY_EVENTS = 1000


class AuditLog:
    _instance: Optional["AuditLog"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, log_file: Path = AUDIT_FILE) -> None:
        self._log_file = log_file
        self._lock = threading.RLock()
        self._events: deque[dict[str, Any]] = deque(maxlen=_MAX_MEMORY_EVENTS)
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self._load_recent()

    @classmethod
    def get_instance(cls) -> "AuditLog":
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load_recent(self) -> None:
        if not self._log_file.is_file():
            return
        try:
            lines = self._log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            for line in lines[-_MAX_MEMORY_EVENTS:]:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        self._events.append(item)
                except json.JSONDecodeError:
                    continue
        except OSError:
            pass

    def register_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if cb not in self._listeners:
                self._listeners.append(cb)

    def unregister_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if cb in self._listeners:
                self._listeners.remove(cb)

    def record(
        self,
        *,
        category: str,
        actor: str,
        action: str,
        status: str = "ok",
        detail: str = "",
        provider: str = "",
        model: str = "",
        tokens_in: int = 0,
        tokens_out: int = 0,
        latency_ms: float = 0.0,
        cost_usd: float = 0.0,
        meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        event = {
            "id": uuid.uuid4().hex[:12],
            "timestamp": time.time(),
            "category": str(category or "system")[:32],
            "actor": str(actor or "system")[:64],
            "action": str(action or "")[:120],
            "status": str(status or "ok")[:16],
            "detail": str(detail or "")[:1200],
            "provider": str(provider or "")[:40],
            "model": str(model or "")[:80],
            "tokens_in": max(0, int(tokens_in or 0)),
            "tokens_out": max(0, int(tokens_out or 0)),
            "latency_ms": round(max(0.0, float(latency_ms or 0.0)), 1),
            "cost_usd": round(max(0.0, float(cost_usd or 0.0)), 6),
            "meta": meta or {},
        }
        listeners: list[Callable[[dict[str, Any]], None]]
        with self._lock:
            self._events.append(event)
            listeners = list(self._listeners)
            try:
                self._log_file.parent.mkdir(parents=True, exist_ok=True)
                with self._log_file.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(event, ensure_ascii=False) + "\n")
            except OSError:
                pass
        for cb in listeners:
            try:
                cb(event)
            except Exception:
                pass
        return event

    def query(
        self,
        *,
        limit: int = 200,
        category: str = "",
        status: str = "",
        actor: str = "",
        search: str = "",
    ) -> list[dict[str, Any]]:
        cat = category.strip().lower()
        st = status.strip().lower()
        act = actor.strip().lower()
        q = search.strip().lower()
        with self._lock:
            items = list(reversed(self._events))
        out: list[dict[str, Any]] = []
        for ev in items:
            if cat and ev.get("category", "").lower() != cat:
                continue
            if st and ev.get("status", "").lower() != st:
                continue
            if act and act not in ev.get("actor", "").lower():
                continue
            if q:
                blob = f"{ev.get('actor','')} {ev.get('action','')} {ev.get('detail','')} {ev.get('provider','')} {ev.get('model','')}".lower()
                if q not in blob:
                    continue
            out.append(ev)
            if len(out) >= max(1, min(1000, int(limit))):
                break
        return out

    def stats(self) -> dict[str, Any]:
        with self._lock:
            items = list(self._events)
        total = len(items)
        errors = sum(1 for e in items if e.get("status") == "error")
        blocked = sum(1 for e in items if e.get("status") == "blocked")
        tokens_in = sum(int(e.get("tokens_in") or 0) for e in items)
        tokens_out = sum(int(e.get("tokens_out") or 0) for e in items)
        cost_usd = round(sum(float(e.get("cost_usd") or 0.0) for e in items), 6)
        latencies = [float(e.get("latency_ms") or 0.0) for e in items if float(e.get("latency_ms") or 0.0) > 0]
        avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
        by_category: dict[str, int] = {}
        by_provider: dict[str, int] = {}
        for e in items:
            c = e.get("category") or "other"
            by_category[c] = by_category.get(c, 0) + 1
            p = e.get("provider")
            if p:
                by_provider[p] = by_provider.get(p, 0) + 1
        return {
            "total_events": total,
            "error_count": errors,
            "blocked_count": blocked,
            "error_rate": round((errors / total) * 100, 2) if total else 0.0,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "total_tokens": tokens_in + tokens_out,
            "cost_usd": cost_usd,
            "avg_latency_ms": avg_latency,
            "by_category": by_category,
            "by_provider": by_provider,
        }

    def export_csv(self, **filters: Any) -> str:
        rows = self.query(limit=1000, **filters)
        buf = io.StringIO()
        fields = [
            "id", "timestamp", "category", "actor", "action", "status",
            "provider", "model", "tokens_in", "tokens_out", "latency_ms",
            "cost_usd", "detail",
        ]
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
        return buf.getvalue()

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            try:
                if self._log_file.is_file():
                    self._log_file.unlink()
            except OSError:
                pass


def log_event(**kwargs: Any) -> dict[str, Any]:
    return AuditLog.get_instance().record(**kwargs)
