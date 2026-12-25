"""
core/confirm.py — Human-in-the-Loop confirmation queue the model cannot forge.

Supports multiple concurrent pending approvals (for parallel agents) while
preserving the original single-banner `bind()` / `request()` / `resolve()` API
used by `main.py` and existing actions.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from core.audit_log import log_event

TIMEOUT_SECONDS = 120.0


@dataclass
class _Pending:
    id: str
    key: str
    title: str
    detail: str
    run: Callable[[], str]
    at: float
    wall_at: float
    agent_name: str = "ULTRON"
    risk_level: str = "high"


_queue: list[_Pending] = []
_pending: Optional[_Pending] = None
_lock = threading.Lock()

_show_cb: Optional[Callable[[str, str], None]] = None
_hide_cb: Optional[Callable[[], None]] = None
_log_cb: Optional[Callable[[str], None]] = None
_queue_cb: Optional[Callable[[list[dict]], None]] = None


def bind(show, hide, log=None, on_queue_change=None) -> None:
    """Wire this module to the HUD / React studio bridge."""
    global _show_cb, _hide_cb, _log_cb, _queue_cb
    _show_cb, _hide_cb, _log_cb = show, hide, log
    if on_queue_change is not None:
        _queue_cb = on_queue_change


def set_queue_listener(cb: Optional[Callable[[list[dict]], None]]) -> None:
    global _queue_cb
    _queue_cb = cb


def _log(msg: str) -> None:
    if _log_cb:
        try:
            _log_cb(msg)
        except Exception:
            pass


def _prune_locked() -> None:
    global _pending
    now = time.monotonic()
    alive = [p for p in _queue if now - p.at <= TIMEOUT_SECONDS]
    _queue[:] = alive
    _pending = _queue[-1] if _queue else None


def _serialize(p: _Pending) -> dict:
    return {
        "id": p.id,
        "key": p.key,
        "title": p.title,
        "detail": p.detail,
        "agent_name": p.agent_name,
        "risk_level": p.risk_level,
        "created_at": p.wall_at,
        "expires_at": p.wall_at + TIMEOUT_SECONDS,
    }


def _emit_queue() -> None:
    if _queue_cb is None:
        return
    try:
        _queue_cb(list_pending())
    except Exception:
        pass


def list_pending() -> list[dict]:
    with _lock:
        _prune_locked()
        return [_serialize(p) for p in _queue]


def request(
    key: str,
    title: str,
    detail: str,
    run: Callable[[], str],
    *,
    agent_name: str = "ULTRON",
    risk_level: str = "high",
    allow_headless: bool = False,
) -> str:
    """Park an irreversible action behind the human confirmation queue."""
    global _pending
    if _show_cb is None and _queue_cb is None and not allow_headless:
        return (
            f"I cannot confirm '{title}' right now because the interface is "
            f"not available, so I have not done it."
        )

    item = _Pending(
        id=uuid.uuid4().hex[:10],
        key=key,
        title=title,
        detail=detail,
        run=run,
        at=time.monotonic(),
        wall_at=time.time(),
        agent_name=agent_name,
        risk_level=risk_level,
    )
    with _lock:
        _prune_locked()
        _queue.append(item)
        _pending = item

    if _show_cb is not None:
        try:
            _show_cb(title, detail)
        except Exception as e:
            with _lock:
                _queue[:] = [p for p in _queue if p.id != item.id]
            return f"Could not ask for confirmation: {e}. Nothing was done."

    _emit_queue()
    _log(f"SYS: Awaiting confirmation — {title}")
    log_event(category="approval", actor=agent_name, action="requested", status="warn", detail=f"{title}: {detail[:240]}")
    return (
        f"[CONFIRMATION_PENDING] I have put a confirmation on screen for: {title}. "
        f"Say ONE short sentence in the user's own language telling them you need "
        f"them to confirm it on the HUD before you do it. Do not claim it is done."
    )


def _execute_decision(p: _Pending, accepted: bool) -> dict:
    if time.monotonic() - p.at > TIMEOUT_SECONDS:
        _log(f"SYS: Confirmation expired — {p.title}")
        log_event(category="approval", actor="user", action="expired", status="warn", detail=p.title)
        return {"ok": False, "status": "expired", "title": p.title}

    if not accepted:
        _log(f"SYS: Cancelled — {p.title}")
        log_event(category="approval", actor="user", action="rejected", status="blocked", detail=p.title)
        return {"ok": True, "status": "rejected", "title": p.title}

    def _worker():
        try:
            result = p.run() or "Done."
            _log(f"SYS: Confirmed — {p.title}. {result}")
            log_event(category="approval", actor="user", action="approved", status="ok", detail=f"{p.title}: {str(result)[:240]}")
        except Exception as e:
            _log(f"ERR: {p.title} failed — {e}")
            log_event(category="approval", actor="user", action="approved_failed", status="error", detail=f"{p.title}: {e}")

    threading.Thread(target=_worker, daemon=True, name=f"confirm-{p.key}").start()
    return {"ok": True, "status": "approved", "title": p.title}


def resolve(accepted: bool) -> None:
    """Resolve the newest pending confirmation (legacy HUD button handler)."""
    global _pending
    with _lock:
        _prune_locked()
        p = _queue.pop() if _queue else None
        _pending = _queue[-1] if _queue else None
        remaining = list(_queue)

    if _hide_cb and not remaining:
        try:
            _hide_cb()
        except Exception:
            pass
    _emit_queue()

    if p is not None:
        _execute_decision(p, accepted)


def resolve_by_id(approval_id: str, accepted: bool) -> dict:
    """Resolve a specific queued approval item by id."""
    global _pending
    with _lock:
        _prune_locked()
        idx = next((i for i, p in enumerate(_queue) if p.id == approval_id), None)
        if idx is None:
            return {"ok": False, "status": "not_found"}
        p = _queue.pop(idx)
        _pending = _queue[-1] if _queue else None
        remaining = list(_queue)

    if _hide_cb and not remaining:
        try:
            _hide_cb()
        except Exception:
            pass
    _emit_queue()
    return _execute_decision(p, accepted)


def pending_title() -> str:
    """'' when nothing is waiting."""
    with _lock:
        _prune_locked()
        return _queue[-1].title if _queue else ""
