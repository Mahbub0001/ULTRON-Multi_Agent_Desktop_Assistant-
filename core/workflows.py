"""
Reusable multi-agent Workflow / Automation Templates engine.

Persists templates in `config/workflows.json`. Each template is a DAG of steps
with `depends_on` edges: steps whose dependencies are satisfied execute in
parallel across the AgentTown pool, passing outputs forward via
`{{input}}` and `{{prev.<step_id>}}` placeholders.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Optional

from core.audit_log import log_event


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


WORKFLOWS_FILE = _base_dir() / "config" / "workflows.json"

DEFAULT_WORKFLOWS: list[dict[str, Any]] = [
    {
        "id": "research-write-review",
        "name": "Research → Write Doc → Review",
        "description": "Alice gathers verified facts, Dave drafts an executive brief, and Carol runs a quick sanity check.",
        "category": "Research",
        "steps": [
            {
                "id": "research",
                "name": "Deep Research",
                "agent_id": "alice",
                "prompt_template": "Research thoroughly and summarize key verified facts for:\n{{input}}",
                "depends_on": [],
            },
            {
                "id": "draft",
                "name": "Executive Brief",
                "agent_id": "dave",
                "prompt_template": "Draft a clear, structured executive brief based on this research:\n\n{{prev.research}}\n\nOriginal request: {{input}}",
                "depends_on": ["research"],
            },
            {
                "id": "review",
                "name": "Action Checklist",
                "agent_id": "carol",
                "prompt_template": "Review this brief and produce a concise operational checklist with next steps:\n\n{{prev.draft}}",
                "depends_on": ["draft"],
            },
        ],
    },
    {
        "id": "parallel-audit",
        "name": "Parallel Code + Ops Audit",
        "description": "Bob audits code quality and Carol audits system health simultaneously, then Dave combines both into one report.",
        "category": "Engineering",
        "steps": [
            {
                "id": "code_audit",
                "name": "Code Review",
                "agent_id": "bob",
                "prompt_template": "Inspect and summarize code structure, bugs, or improvements for: {{input}}",
                "depends_on": [],
            },
            {
                "id": "ops_audit",
                "name": "System Health Check",
                "agent_id": "carol",
                "prompt_template": "Check relevant environment files, disk/process health, or configuration risks for: {{input}}",
                "depends_on": [],
            },
            {
                "id": "combined_report",
                "name": "Unified Summary",
                "agent_id": "dave",
                "prompt_template": "Combine these two parallel audits into one clean executive report.\n\n## Code Audit\n{{prev.code_audit}}\n\n## Ops Audit\n{{prev.ops_audit}}",
                "depends_on": ["code_audit", "ops_audit"],
            },
        ],
    },
    {
        "id": "feature-build-verify",
        "name": "Design → Build → Document",
        "description": "Alice researches best practices, Bob implements & tests the solution, and Dave writes documentation.",
        "category": "Development",
        "steps": [
            {
                "id": "spec",
                "name": "Requirements & Research",
                "agent_id": "alice",
                "prompt_template": "Outline concise technical requirements and best practices for: {{input}}",
                "depends_on": [],
            },
            {
                "id": "implement",
                "name": "Implement & Test",
                "agent_id": "bob",
                "prompt_template": "Implement and verify the following requirement:\n\n{{prev.spec}}\n\nGoal: {{input}}",
                "depends_on": ["spec"],
            },
            {
                "id": "docs",
                "name": "Release Notes",
                "agent_id": "dave",
                "prompt_template": "Write clear user-facing documentation and changelog for:\n\n{{prev.implement}}",
                "depends_on": ["implement"],
            },
        ],
    },
]


def _render_template(tpl: str, user_input: str, outputs: dict[str, str]) -> str:
    text = tpl.replace("{{input}}", user_input)
    return re.sub(
        r"\{\{prev\.([a-zA-Z0-9_-]+)\}\}",
        lambda m: outputs.get(m.group(1), ""),
        text,
    )


class WorkflowEngine:
    _instance: Optional["WorkflowEngine"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, config_file: Path = WORKFLOWS_FILE) -> None:
        self._config_file = config_file
        self._lock = threading.RLock()
        self._templates: list[dict[str, Any]] = self._load()
        self._runs: dict[str, dict[str, Any]] = {}
        self._cancel_flags: dict[str, threading.Event] = {}
        self._listeners: list[Callable[[dict[str, Any]], None]] = []

    @classmethod
    def get_instance(cls) -> "WorkflowEngine":
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self) -> list[dict[str, Any]]:
        if self._config_file.is_file():
            try:
                raw = json.loads(self._config_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("workflows"), list):
                    return raw["workflows"]
            except Exception:
                pass
        return json.loads(json.dumps(DEFAULT_WORKFLOWS))

    def _save_locked(self) -> None:
        self._config_file.parent.mkdir(parents=True, exist_ok=True)
        self._config_file.write_text(json.dumps({"workflows": self._templates}, indent=2), encoding="utf-8")

    def register_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if cb not in self._listeners:
                self._listeners.append(cb)

    def _emit(self, run: dict[str, Any]) -> None:
        snap = json.loads(json.dumps(run))
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(snap)
            except Exception:
                pass

    def list_templates(self) -> list[dict[str, Any]]:
        with self._lock:
            return json.loads(json.dumps(self._templates))

    def upsert_template(self, tpl: dict[str, Any]) -> dict[str, Any]:
        name = str(tpl.get("name") or "").strip()
        if not name:
            raise ValueError("Workflow name is required.")
        steps = tpl.get("steps") or []
        if not isinstance(steps, list) or not steps:
            raise ValueError("Workflow must contain at least one step.")
        wf_id = str(tpl.get("id") or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or uuid.uuid4().hex[:8])
        clean_steps = []
        for i, s in enumerate(steps):
            sid = str(s.get("id") or f"step_{i+1}").strip()
            clean_steps.append({
                "id": sid,
                "name": str(s.get("name") or sid).strip(),
                "agent_id": str(s.get("agent_id") or "alice").strip(),
                "prompt_template": str(s.get("prompt_template") or "{{input}}"),
                "depends_on": [str(d).strip() for d in (s.get("depends_on") or []) if str(d).strip()],
            })
        record = {
            "id": wf_id,
            "name": name,
            "description": str(tpl.get("description") or "").strip(),
            "category": str(tpl.get("category") or "Custom").strip(),
            "steps": clean_steps,
        }
        with self._lock:
            idx = next((i for i, w in enumerate(self._templates) if w["id"] == wf_id), None)
            if idx is not None:
                self._templates[idx] = record
            else:
                self._templates.append(record)
            self._save_locked()
        log_event(category="workflow", actor="user", action="save_template", status="ok", detail=name)
        return record

    def delete_template(self, wf_id: str) -> bool:
        with self._lock:
            before = len(self._templates)
            self._templates = [w for w in self._templates if w["id"] != wf_id]
            removed = len(self._templates) < before
            if removed:
                self._save_locked()
        return removed

    def list_runs(self) -> list[dict[str, Any]]:
        with self._lock:
            return sorted(
                (json.loads(json.dumps(r)) for r in self._runs.values()),
                key=lambda x: x.get("started_at", 0),
                reverse=True,
            )[:30]

    def cancel_run(self, run_id: str) -> bool:
        with self._lock:
            flag = self._cancel_flags.get(run_id)
            run = self._runs.get(run_id)
            if not flag or not run:
                return False
            flag.set()
            run["status"] = "cancelled"
        self._emit(run)
        return True

    def start_run(self, wf_id: str, user_input: str, agent_manager: Any, *, async_exec: bool = True) -> dict[str, Any]:
        with self._lock:
            tpl = next((w for w in self._templates if w["id"] == wf_id), None)
        if not tpl:
            raise ValueError(f"Workflow '{wf_id}' not found.")
        run_id = f"run_{uuid.uuid4().hex[:8]}"
        cancel_ev = threading.Event()
        run: dict[str, Any] = {
            "id": run_id,
            "workflow_id": wf_id,
            "workflow_name": tpl["name"],
            "input": user_input,
            "status": "running",
            "started_at": time.time(),
            "finished_at": None,
            "steps": {
                s["id"]: {
                    "id": s["id"],
                    "name": s["name"],
                    "agent_id": s["agent_id"],
                    "depends_on": s.get("depends_on", []),
                    "status": "pending",
                    "output": "",
                    "error": "",
                }
                for s in tpl["steps"]
            },
        }
        with self._lock:
            self._runs[run_id] = run
            self._cancel_flags[run_id] = cancel_ev
        self._emit(run)
        log_event(category="workflow", actor="user", action="start_run", status="ok",
                  detail=f"{tpl['name']} ({run_id})")

        def _execute() -> None:
            outputs: dict[str, str] = {}
            remaining = list(tpl["steps"])
            failed = False

            def _run_step(step: dict[str, Any]) -> tuple[str, bool, str]:
                sid = step["id"]
                with self._lock:
                    run["steps"][sid]["status"] = "running"
                self._emit(run)
                prompt = _render_template(step["prompt_template"], user_input, outputs)
                agent = agent_manager.get_agent(step["agent_id"])
                if not agent:
                    return sid, False, f"Agent '{step['agent_id']}' not found."
                ok = agent_manager.dispatch_task(agent.name, prompt, async_exec=False)
                if not ok:
                    return sid, False, f"Agent '{agent.name}' could not accept task."
                success = agent.state.value == "COMPLETED"
                return sid, success, agent.latest_result

            try:
                while remaining and not cancel_ev.is_set() and not failed:
                    ready = [s for s in remaining if all(d in outputs for d in s.get("depends_on", []))]
                    if not ready:
                        failed = True
                        break
                    for s in ready:
                        remaining.remove(s)
                    with ThreadPoolExecutor(max_workers=max(1, len(ready))) as pool:
                        results = list(pool.map(_run_step, ready))
                    for sid, ok, text in results:
                        with self._lock:
                            if ok:
                                outputs[sid] = text
                                run["steps"][sid]["status"] = "completed"
                                run["steps"][sid]["output"] = text
                            else:
                                failed = True
                                run["steps"][sid]["status"] = "error"
                                run["steps"][sid]["error"] = text
                        self._emit(run)
            finally:
                with self._lock:
                    if cancel_ev.is_set():
                        run["status"] = "cancelled"
                    elif failed:
                        run["status"] = "error"
                    else:
                        run["status"] = "completed"
                    run["finished_at"] = time.time()
                self._emit(run)
                log_event(category="workflow", actor="engine", action="finish_run",
                          status="ok" if run["status"] == "completed" else run["status"],
                          detail=f"{tpl['name']} ({run_id}) -> {run['status']}")

        if async_exec:
            threading.Thread(target=_execute, daemon=True, name=f"wf-{run_id}").start()
        else:
            _execute()
        return json.loads(json.dumps(run))
