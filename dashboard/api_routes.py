"""
dashboard/api_routes.py — Enterprise REST + WebSocket API for the ULTRON React UI.

Mounted onto `DashboardServer.app`. Loopback desktop connections are allowed
(with same-origin CSRF protection); LAN connections must present a paired
remote bearer token from `DashboardServer._tokens`.
"""
from __future__ import annotations

import ast
import asyncio
import json
import platform
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

import psutil
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from core import confirm as confirm_gate
from core import undo as undo_stack
from core.agent_town import ALL_AGENT_TOOLS, AgentTownManager
from core.audit_log import AuditLog, log_event
from core.provider_manager import ProviderManager
from core.secret_vault import SecretVault
from core.security import SecurityPolicy
from core.workflows import WorkflowEngine
from memory import config_manager

BASE_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
UI_PREFS_FILE = BASE_DIR / "config" / "ui_prefs.json"
PLUGINS_DIR = BASE_DIR / "plugins"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

DEFAULT_UI_PREFS: dict[str, Any] = {
    "theme": "obsidian",      # obsidian | light | midnight | slate
    "accent": "#00d4ff",
    "density": "comfortable", # compact | comfortable
    "fontScale": "normal",    # small | normal | large
    "showFaceWireframe": True,
    "showFaceSurface": True,
    "panels": [
        {"id": "avatar", "visible": True},
        {"id": "dispatch", "visible": True},
        {"id": "agents", "visible": True},
        {"id": "telemetry", "visible": True},
        {"id": "feed", "visible": True},
    ],
}

_MESH_JSON_CACHE: Optional[dict[str, Any]] = None


def _export_avatar_mesh() -> dict[str, Any]:
    global _MESH_JSON_CACHE
    if _MESH_JSON_CACHE is None:
        from core.avatar_mesh import JAW_MAX, JAW_PIVOT, get_head_mesh
        m = get_head_mesh()
        _MESH_JSON_CACHE = {
            "verts": m["verts"].round(5).tolist(),
            "normals": m["normals"].round(4).tolist(),
            "faces": m["faces"].tolist(),
            "edges": m["edges"].tolist(),
            "jaw": m["jaw"].round(4).tolist(),
            "brow": m["brow"].round(4).tolist(),
            "lips": m["lips"].round(4).tolist(),
            "lip_centre": [round(float(x), 5) for x in m["lip_centre"]],
            "fade": m["fade"].round(4).tolist(),
            "face_group": m["face_group"].tolist(),
            "landmarks": {k: v.tolist() for k, v in m["landmarks"].items()},
            "span": [round(float(x), 5) for x in m["span"]],
            "jaw_pivot": list(JAW_PIVOT),
            "jaw_max": JAW_MAX,
        }
    return _MESH_JSON_CACHE


def _is_loopback(host: str) -> bool:
    return host in ("127.0.0.1", "::1", "localhost", "testclient")


def _origin_ok(origin: str) -> bool:
    if not origin:
        return True
    return bool(re.match(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", origin, re.IGNORECASE))


def _load_ui_prefs() -> dict[str, Any]:
    prefs = json.loads(json.dumps(DEFAULT_UI_PREFS))
    if UI_PREFS_FILE.is_file():
        try:
            raw = json.loads(UI_PREFS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                prefs.update(raw)
        except Exception:
            pass
    return prefs


def _save_ui_prefs(patch: dict[str, Any]) -> dict[str, Any]:
    cur = _load_ui_prefs()
    for k in ("theme", "accent", "density", "fontScale", "showFaceWireframe", "showFaceSurface", "panels"):
        if k in patch:
            cur[k] = patch[k]
    UI_PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
    UI_PREFS_FILE.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    return cur


def _system_telemetry() -> dict[str, Any]:
    try:
        import ultron_native
        native_ok = True
        native_ver = getattr(ultron_native, "__version__", "0.1.0")
    except Exception:
        native_ok = False
        native_ver = ""
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(BASE_DIR.anchor or BASE_DIR))
    batt = None
    try:
        b = psutil.sensors_battery()
        if b is not None:
            batt = {"percent": round(b.percent, 1), "plugged": bool(b.power_plugged)}
    except Exception:
        pass
    return {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_percent": vm.percent,
        "ram_used_gb": round(vm.used / (1024 ** 3), 2),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "disk_percent": disk.percent,
        "disk_free_gb": round(disk.free / (1024 ** 3), 1),
        "battery": batt,
        "platform": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "rust_native": native_ok,
        "rust_version": native_ver,
        "timestamp": time.time(),
    }


class StudioHub:
    """In-memory live state bridge shared between `ui.py` (JarvisUI) and WebSocket clients."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.state: str = "LISTENING"
        self.speaking: bool = False
        self.muted: bool = False
        self.audio_level: float = 0.0
        self.viseme_open: float = 0.0
        self.viseme_wide: float = 0.0
        self.logs: list[dict[str, Any]] = []
        self.content: Optional[dict[str, str]] = None
        self.quiz: Optional[dict[str, Any]] = None
        self.review: Optional[dict[str, Any]] = None
        self.reconfig_needed: bool = False
        self.callbacks: dict[str, Any] = {}
        self.ws_clients: set[WebSocket] = set()
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._wired = False

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        if not self._wired:
            self._wired = True
            AgentTownManager.get_instance().register_listener(
                lambda agent: self.emit({"type": "agent_update", "agent": agent.to_dict()})
            )
            WorkflowEngine.get_instance().register_listener(
                lambda run: self.emit({"type": "workflow_update", "run": run})
            )
            AuditLog.get_instance().register_listener(
                lambda ev: self.emit({"type": "audit_event", "event": ev})
            )
            confirm_gate.set_queue_listener(
                lambda items: self.emit({"type": "approvals", "items": items})
            )

    def emit(self, msg: dict[str, Any]) -> None:
        loop = self.loop
        if loop is None or loop.is_closed() or not self.ws_clients:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._broadcast(msg), loop)
        except Exception:
            pass

    async def _broadcast(self, msg: dict[str, Any]) -> None:
        dead: set[WebSocket] = set()
        for ws in list(self.ws_clients):
            try:
                await ws.send_json(msg)
            except Exception:
                dead.add(ws)
        self.ws_clients -= dead

    def add_log(self, text: str) -> None:
        entry = {"text": str(text), "ts": time.time()}
        with self.lock:
            self.logs.append(entry)
            if len(self.logs) > 400:
                self.logs = self.logs[-400:]
        self.emit({"type": "log", "entry": entry})

    def set_state(self, state: str) -> None:
        s = str(state or "LISTENING").upper()
        with self.lock:
            self.state = s
            self.speaking = s == "SPEAKING"
        self.emit({"type": "state", "state": s, "speaking": self.speaking, "muted": self.muted})

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "assistant_name": config_manager.get_assistant_name(),
                "user_name": config_manager.get_user_name(),
                "state": self.state,
                "speaking": self.speaking,
                "muted": self.muted,
                "audio_level": self.audio_level,
                "reconfig_needed": self.reconfig_needed,
                "logs": list(self.logs[-120:]),
                "content": self.content,
                "quiz": self.quiz,
                "review": self.review,
                "approvals": confirm_gate.list_pending(),
                "ui_prefs": _load_ui_prefs(),
                "telemetry": _system_telemetry(),
            }


def _scan_plugins(hub: StudioHub) -> list[dict[str, Any]]:
    cb = hub.callbacks.get("get_plugins")
    if callable(cb):
        try:
            items = list(cb() or [])
            settings_cb = hub.callbacks.get("get_plugin_settings")
            schemas = list(settings_cb() or []) if callable(settings_cb) else []
            by_plugin = {s.get("plugin"): s for s in schemas if isinstance(s, dict)}
            for it in items:
                it["settings_schema"] = by_plugin.get(it.get("name"))
            return items
        except Exception:
            pass
    # Standalone dashboard mode (without main.py plugin registry)
    from core.plugin_loader import discover_plugins
    reg = discover_plugins(PLUGINS_DIR, set(), logger=lambda _m: None)
    items = reg.list_for_ui()
    by_plugin = {s.get("plugin"): s for s in reg.settings_schemas()}
    for it in items:
        it["settings_schema"] = by_plugin.get(it.get("name"))
    return items


def register_studio_routes(app: FastAPI, server: Any, hub: Optional[StudioHub] = None) -> StudioHub:
    """Attach all enterprise studio routes and `/ws/studio` onto `app`."""
    studio = hub or StudioHub()

    def _authorized(req: Request) -> bool:
        tok = req.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if tok and tok in server._tokens:
            return True
        host = req.client.host if req.client else ""
        origin = req.headers.get("origin", "")
        return _is_loopback(host) and _origin_ok(origin)

    def _deny() -> JSONResponse:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    # ── Avatar & Health ─────────────────────────────────────────────────────
    @app.get("/api/avatar/mesh")
    async def avatar_mesh(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse(_export_avatar_mesh())

    @app.get("/api/studio/health")
    async def studio_health(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse({
            "ok": True,
            "version": "2.0.0",
            "assistant_name": config_manager.get_assistant_name(),
            "active_provider": ProviderManager.get_instance().list_public()["active_provider"],
            "telemetry": _system_telemetry(),
        })

    @app.get("/api/studio/state")
    async def studio_state(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse(studio.snapshot())

    @app.post("/api/studio/command")
    async def studio_command(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        text = str(body.get("text") or "").strip()
        if not text:
            return JSONResponse({"ok": False, "error": "Command cannot be empty."}, status_code=400)
        studio.add_log(f"YOU: {text}")
        log_event(category="system", actor="user", action="command", status="ok", detail=text[:240])
        cb = studio.callbacks.get("on_text_command")
        if callable(cb):
            cb(text)
            return JSONResponse({"ok": True, "dispatched": "assistant"})
        await server._command_queue.put(text)
        if server._wake_callback:
            server._wake_callback()
        return JSONResponse({"ok": True, "dispatched": "queue"})

    @app.post("/api/studio/control")
    async def studio_control(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        action = str(body.get("action") or "").strip().lower()
        if action == "toggle_mute":
            with studio.lock:
                studio.muted = not studio.muted
                if studio.muted:
                    studio.state = "MUTED"
                    studio.speaking = False
                elif studio.state == "MUTED":
                    studio.state = "LISTENING"
            studio.emit({"type": "state", "state": studio.state, "speaking": studio.speaking, "muted": studio.muted})
            return JSONResponse({"ok": True, "muted": studio.muted})
        if action == "interrupt":
            cb = studio.callbacks.get("on_interrupt")
            if callable(cb):
                cb()
            studio.add_log("SYS: Interrupt signal sent.")
            return JSONResponse({"ok": True})
        if action == "wake":
            cb = studio.callbacks.get("on_wake_manual")
            if callable(cb):
                cb()
            elif server._wake_callback:
                server._wake_callback()
            studio.set_state("LISTENING")
            return JSONResponse({"ok": True})
        if action == "demo_speak":
            # Optional harmless avatar preview trigger from UI
            studio.set_state("SPEAKING" if not studio.speaking else "LISTENING")
            return JSONResponse({"ok": True, "speaking": studio.speaking})
        return JSONResponse({"ok": False, "error": f"Unknown control action '{action}'"}, status_code=400)

    @app.get("/api/studio/remote-key")
    async def studio_remote_key(req: Request):
        if not _authorized(req):
            return _deny()
        key = server.new_key()
        return JSONResponse({
            "ok": True,
            "key": key,
            "url": server.get_url(),
            "auto_login_url": f"{server.get_url()}/auto-login?key={key}",
            "manual_url": server.get_manual_url(),
        })

    # ── UI & Assistant Preferences ──────────────────────────────────────────
    @app.get("/api/settings/ui")
    async def get_ui_prefs(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse(_load_ui_prefs())

    @app.put("/api/settings/ui")
    async def put_ui_prefs(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse(_save_ui_prefs(await req.json()))

    @app.get("/api/settings/assistant")
    async def get_assistant_settings(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse({
            "assistant_name": config_manager.get_assistant_name(),
            "user_name": config_manager.get_user_name(),
            "voice_name": config_manager.get_voice(),
            "available_voices": config_manager.AVAILABLE_VOICES,
            "response_language": config_manager.get_response_language(),
            "wake_word_enabled": config_manager.get_wake_word_enabled(),
            "push_to_talk_enabled": config_manager.get_push_to_talk_enabled(),
            "media_resolution": config_manager.get_media_resolution(),
            "turn_tuning": config_manager.get_turn_tuning(),
            "android_device_ip": config_manager.get_android_ip(),
        })

    @app.put("/api/settings/assistant")
    async def put_assistant_settings(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        if "assistant_name" in body or "user_name" in body:
            config_manager.save_assistant_config(
                str(body.get("assistant_name", config_manager.get_assistant_name())),
                str(body.get("user_name", config_manager.get_user_name())),
            )
        if "voice_name" in body:
            config_manager.save_voice(str(body["voice_name"]))
            cb = studio.callbacks.get("on_voice_change")
            if callable(cb):
                cb(config_manager.get_voice())
        if "response_language" in body:
            config_manager._patch_config(response_language=str(body["response_language"]).strip() or "Bengali")
        if "wake_word_enabled" in body:
            config_manager.save_wake_word_enabled(bool(body["wake_word_enabled"]))
        if "push_to_talk_enabled" in body:
            config_manager.save_push_to_talk_enabled(bool(body["push_to_talk_enabled"]))
        if "media_resolution" in body:
            config_manager.save_media_resolution(str(body["media_resolution"]))
        if "turn_tuning" in body and isinstance(body["turn_tuning"], dict):
            config_manager.save_turn_tuning(body["turn_tuning"])
        if "android_device_ip" in body:
            config_manager.save_android_ip(str(body["android_device_ip"]))
        log_event(category="system", actor="user", action="update_assistant_settings", status="ok")
        return JSONResponse({"ok": True})

    # ── Custom Agents & Parallel Execution ──────────────────────────────────
    @app.get("/api/agents")
    async def list_agents(req: Request):
        if not _authorized(req):
            return _deny()
        mgr = AgentTownManager.get_instance()
        return JSONResponse({
            "agents": [a.to_dict() for a in mgr.get_all_agents()],
            "max_concurrency": mgr.get_max_concurrency(),
            "all_tools": list(ALL_AGENT_TOOLS),
        })

    @app.post("/api/agents")
    async def create_agent(req: Request):
        if not _authorized(req):
            return _deny()
        try:
            agent = AgentTownManager.get_instance().create_agent(await req.json())
            return JSONResponse({"ok": True, "agent": agent.to_dict()})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.put("/api/agents/settings/concurrency")
    async def set_concurrency(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        n = AgentTownManager.get_instance().set_max_concurrency(int(body.get("max_concurrency", 4)))
        return JSONResponse({"ok": True, "max_concurrency": n})

    @app.post("/api/agents/parallel")
    async def dispatch_parallel(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        assignments = body.get("assignments") or []
        return JSONResponse({"ok": True, **AgentTownManager.get_instance().dispatch_parallel(assignments)})

    @app.post("/api/agents/swarm")
    async def dispatch_swarm(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        goal = str(body.get("goal") or "").strip()
        if not goal:
            return JSONResponse({"ok": False, "error": "Goal is required."}, status_code=400)
        try:
            res = await asyncio.get_event_loop().run_in_executor(
                None, AgentTownManager.get_instance().dispatch_swarm_task, goal
            )
            return JSONResponse({"ok": True, **res})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    @app.put("/api/agents/{agent_id}")
    async def update_agent(agent_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        try:
            agent = AgentTownManager.get_instance().update_agent(agent_id, await req.json())
            return JSONResponse({"ok": True, "agent": agent.to_dict()})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)

    @app.delete("/api/agents/{agent_id}")
    async def delete_agent(agent_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        ok = AgentTownManager.get_instance().delete_agent(agent_id)
        return JSONResponse({"ok": ok}, status_code=200 if ok else 404)

    @app.post("/api/agents/{agent_id}/duplicate")
    async def duplicate_agent(agent_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        try:
            agent = AgentTownManager.get_instance().duplicate_agent(agent_id)
            return JSONResponse({"ok": True, "agent": agent.to_dict()})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)

    @app.post("/api/agents/{agent_id}/dispatch")
    async def dispatch_agent(agent_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        task = str(body.get("task") or "").strip()
        queue_if_busy = bool(body.get("queue_if_busy", True))
        ok = AgentTownManager.get_instance().dispatch_task(
            agent_id, task, async_exec=True, queue_if_busy=queue_if_busy
        )
        if not ok:
            return JSONResponse({"ok": False, "error": "Could not dispatch task (agent missing, disabled, or busy)."}, status_code=400)
        return JSONResponse({"ok": True})

    @app.post("/api/agents/{agent_id}/control")
    async def control_agent(agent_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        action = str(body.get("action") or "").strip().lower()
        mgr = AgentTownManager.get_instance()
        fn = {
            "pause": mgr.pause_agent,
            "resume": mgr.resume_agent,
            "cancel": mgr.cancel_agent,
            "retry": mgr.retry_agent,
        }.get(action)
        if not fn:
            return JSONResponse({"ok": False, "error": f"Unknown action '{action}'"}, status_code=400)
        return JSONResponse({"ok": bool(fn(agent_id))})

    # ── Approvals & Undo ────────────────────────────────────────────────────
    @app.get("/api/approvals")
    async def get_approvals(req: Request):
        if not _authorized(req):
            return _deny()
        undo_items = []
        try:
            undo_items = [{"label": getattr(x, "label", str(x))} for x in list(getattr(undo_stack, "_stack", []))[-10:]]
        except Exception:
            pass
        return JSONResponse({"pending": confirm_gate.list_pending(), "undo_stack": undo_items})

    @app.post("/api/approvals/{approval_id}/resolve")
    async def resolve_approval(approval_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        res = confirm_gate.resolve_by_id(approval_id, bool(body.get("accepted", False)))
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)

    @app.post("/api/undo")
    async def trigger_undo(req: Request):
        if not _authorized(req):
            return _deny()
        try:
            fn = getattr(undo_stack, "undo", None) or getattr(undo_stack, "undo_last", None)
            msg = fn() if callable(fn) else "Undo stack empty."
            log_event(category="system", actor="user", action="undo", status="ok", detail=str(msg)[:240])
            return JSONResponse({"ok": True, "result": str(msg)})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)

    # ── Multi-Provider & Encrypted Key Vault ────────────────────────────────
    @app.get("/api/providers")
    async def list_providers(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse(ProviderManager.get_instance().list_public())

    @app.post("/api/providers")
    async def upsert_provider(req: Request):
        if not _authorized(req):
            return _deny()
        try:
            data = ProviderManager.get_instance().upsert_provider(await req.json())
            return JSONResponse({"ok": True, **data})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.put("/api/providers/routing")
    async def set_provider_routing(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        data = ProviderManager.get_instance().set_routing(
            str(body.get("active_provider", "gemini")),
            body.get("fallback_chain"),
        )
        return JSONResponse({"ok": True, **data})

    @app.put("/api/providers/{provider_id}/key")
    async def set_provider_key(provider_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        data = ProviderManager.get_instance().set_api_key(provider_id, str(body.get("api_key") or ""))
        return JSONResponse({"ok": True, **data})

    @app.delete("/api/providers/{provider_id}")
    async def delete_provider(provider_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        try:
            ok = ProviderManager.get_instance().delete_provider(provider_id)
            return JSONResponse({"ok": ok}, status_code=200 if ok else 404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/providers/{provider_id}/test")
    async def test_provider(provider_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        res = await asyncio.get_event_loop().run_in_executor(
            None, ProviderManager.get_instance().test_provider, provider_id
        )
        return JSONResponse(res)

    @app.get("/api/providers/{provider_id}/models")
    async def provider_models(provider_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        res = await asyncio.get_event_loop().run_in_executor(
            None, ProviderManager.get_instance().fetch_models, provider_id
        )
        return JSONResponse(res)

    # ── Observability & Audit Logs ──────────────────────────────────────────
    @app.get("/api/audit")
    async def get_audit(req: Request, limit: int = 200, category: str = "", status: str = "", actor: str = "", search: str = ""):
        if not _authorized(req):
            return _deny()
        audit = AuditLog.get_instance()
        return JSONResponse({
            "events": audit.query(limit=limit, category=category, status=status, actor=actor, search=search),
            "stats": audit.stats(),
        })

    @app.get("/api/audit/export")
    async def export_audit(req: Request, format: str = "json", category: str = "", status: str = "", search: str = ""):
        if not _authorized(req):
            return _deny()
        audit = AuditLog.get_instance()
        if format.lower() == "csv":
            return PlainTextResponse(
                audit.export_csv(category=category, status=status, search=search),
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=ultron-audit.csv"},
            )
        return JSONResponse(
            audit.query(limit=1000, category=category, status=status, search=search),
            headers={"Content-Disposition": "attachment; filename=ultron-audit.json"},
        )

    @app.delete("/api/audit")
    async def clear_audit(req: Request):
        if not _authorized(req):
            return _deny()
        AuditLog.get_instance().clear()
        return JSONResponse({"ok": True})

    # ── Security & Vault ────────────────────────────────────────────────────
    @app.get("/api/security")
    async def get_security(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse({
            "policy": SecurityPolicy.get_instance().get_policy(),
            "vault_encrypted": SecretVault.get_instance().encrypted,
            "secrets": SecretVault.get_instance().list_masked(),
            "paired_devices": len(server._device_sessions),
            "all_tools": list(ALL_AGENT_TOOLS),
        })

    @app.put("/api/security")
    async def put_security(req: Request):
        if not _authorized(req):
            return _deny()
        policy = SecurityPolicy.get_instance().update_policy(await req.json())
        AgentTownManager.get_instance().set_max_concurrency(policy["max_concurrent_agents"])
        return JSONResponse({"ok": True, "policy": policy})

    @app.post("/api/security/rotate-vault")
    async def rotate_vault(req: Request):
        if not _authorized(req):
            return _deny()
        res = SecretVault.get_instance().rotate_key()
        log_event(category="security", actor="user", action="rotate_vault", status="ok" if res.get("ok") else "error")
        return JSONResponse(res)

    # ── Plugins / Skill Marketplace ─────────────────────────────────────────
    @app.get("/api/plugins")
    async def get_plugins(req: Request):
        if not _authorized(req):
            return _deny()
        return JSONResponse({"plugins": _scan_plugins(studio)})

    @app.post("/api/plugins/{name}/toggle")
    async def toggle_plugin(name: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        enabled = bool(body.get("enabled", True))
        config_manager.save_plugin_enabled(name, enabled)
        log_event(category="plugin", actor="user", action="toggle", status="ok", detail=f"{name} -> {enabled}")
        return JSONResponse({"ok": True, "name": name, "enabled": enabled})

    @app.put("/api/plugins/{namespace}/config")
    async def update_plugin_config(namespace: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        values = body.get("values") if isinstance(body.get("values"), dict) else body
        config_manager.save_plugin_config(namespace, values)
        log_event(category="plugin", actor="user", action="update_config", status="ok", detail=namespace)
        return JSONResponse({"ok": True, "namespace": namespace})

    @app.post("/api/plugins/install")
    async def install_plugin(req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        filename = Path(str(body.get("filename") or "")).name
        code = str(body.get("code") or "")
        if not filename.endswith(".py") or filename.startswith("_") or not re.match(r"^[a-zA-Z0-9_.-]+\.py$", filename):
            return JSONResponse({"ok": False, "error": "Invalid plugin filename (use lowercase_name.py)."}, status_code=400)
        try:
            ast.parse(code)
        except SyntaxError as exc:
            return JSONResponse({"ok": False, "error": f"Syntax error on line {exc.lineno}: {exc.msg}"}, status_code=400)
        if "PLUGIN" not in code or "def run" not in code:
            return JSONResponse({"ok": False, "error": "Plugin must define a PLUGIN dict and a run() function."}, status_code=400)
        PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        dest = PLUGINS_DIR / filename
        dest.write_text(code, encoding="utf-8")
        log_event(category="plugin", actor="user", action="install", status="ok", detail=filename)
        return JSONResponse({"ok": True, "file": filename, "plugins": _scan_plugins(studio)})

    @app.delete("/api/plugins/{name}")
    async def delete_plugin(name: str, req: Request):
        if not _authorized(req):
            return _deny()
        safe = re.sub(r"[^a-zA-Z0-9_.-]", "", name)
        target = PLUGINS_DIR / (safe if safe.endswith(".py") else f"{safe}.py")
        if not target.is_file() or target.name.startswith("_"):
            return JSONResponse({"ok": False, "error": "Plugin file not found."}, status_code=404)
        target.unlink()
        log_event(category="plugin", actor="user", action="delete", status="warn", detail=target.name)
        return JSONResponse({"ok": True, "plugins": _scan_plugins(studio)})

    # ── Workflows / Automation Templates ────────────────────────────────────
    @app.get("/api/workflows")
    async def list_workflows(req: Request):
        if not _authorized(req):
            return _deny()
        wf = WorkflowEngine.get_instance()
        return JSONResponse({"workflows": wf.list_templates(), "runs": wf.list_runs()})

    @app.post("/api/workflows")
    async def save_workflow(req: Request):
        if not _authorized(req):
            return _deny()
        try:
            tpl = WorkflowEngine.get_instance().upsert_template(await req.json())
            return JSONResponse({"ok": True, "workflow": tpl})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.delete("/api/workflows/{wf_id}")
    async def delete_workflow(wf_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        ok = WorkflowEngine.get_instance().delete_template(wf_id)
        return JSONResponse({"ok": ok}, status_code=200 if ok else 404)

    @app.post("/api/workflows/{wf_id}/run")
    async def run_workflow(wf_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        body = await req.json()
        user_input = str(body.get("input") or "").strip()
        if not user_input:
            return JSONResponse({"ok": False, "error": "Input prompt is required."}, status_code=400)
        try:
            run = WorkflowEngine.get_instance().start_run(
                wf_id, user_input, AgentTownManager.get_instance(), async_exec=True
            )
            return JSONResponse({"ok": True, "run": run})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)

    @app.post("/api/workflows/runs/{run_id}/cancel")
    async def cancel_workflow_run(run_id: str, req: Request):
        if not _authorized(req):
            return _deny()
        ok = WorkflowEngine.get_instance().cancel_run(run_id)
        return JSONResponse({"ok": ok}, status_code=200 if ok else 404)

    # ── Studio WebSocket (live audio/visemes, agents, workflows, telemetry) ──
    @app.websocket("/ws/studio")
    async def studio_ws(websocket: WebSocket, token: str = ""):
        host = websocket.client.host if websocket.client else ""
        tok = token.strip()
        if not (_is_loopback(host) or (tok and tok in server._tokens)):
            await websocket.close(code=4001)
            return
        await websocket.accept()
        studio.attach_loop(asyncio.get_running_loop())
        studio.ws_clients.add(websocket)
        await websocket.send_json({"type": "snapshot", "data": studio.snapshot()})
        await websocket.send_json({
            "type": "agents_sync",
            "agents": [a.to_dict() for a in AgentTownManager.get_instance().get_all_agents()],
        })

        async def _telemetry_loop() -> None:
            while websocket in studio.ws_clients:
                await asyncio.sleep(2.0)
                try:
                    await websocket.send_json({"type": "telemetry", "data": _system_telemetry()})
                except Exception:
                    break

        async def _avatar_loop() -> None:
            while websocket in studio.ws_clients:
                await asyncio.sleep(0.05)
                try:
                    await websocket.send_json({
                        "type": "avatar",
                        "audio_level": round(studio.audio_level, 3),
                        "viseme_open": round(studio.viseme_open, 3),
                        "viseme_wide": round(studio.viseme_wide, 3),
                        "speaking": studio.speaking,
                        "state": studio.state,
                        "muted": studio.muted,
                    })
                except Exception:
                    break

        t_task = asyncio.create_task(_telemetry_loop())
        a_task = asyncio.create_task(_avatar_loop())
        try:
            while True:
                msg = await websocket.receive_json()
                if msg.get("type") == "command":
                    txt = str(msg.get("text") or "").strip()
                    if txt:
                        studio.add_log(f"YOU: {txt}")
                        cb = studio.callbacks.get("on_text_command")
                        if callable(cb):
                            cb(txt)
                        else:
                            await server._command_queue.put(txt)
        except WebSocketDisconnect:
            pass
        finally:
            studio.ws_clients.discard(websocket)
            t_task.cancel()
            a_task.cancel()

    # ── Serve built React SPA assets ────────────────────────────────────────
    @app.get("/assets/{asset_path:path}")
    async def serve_spa_asset(asset_path: str):
        base = (FRONTEND_DIST / "assets").resolve()
        candidate = (base / asset_path).resolve()
        if candidate.is_relative_to(base) and candidate.is_file():
            return FileResponse(str(candidate))
        return JSONResponse({"error": "Not found"}, status_code=404)

    return studio
