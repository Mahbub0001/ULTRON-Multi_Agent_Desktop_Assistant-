"""
Security & RBAC policy engine for ULTRON agents and tools.

Checks tool allow-lists, directory sandboxes, and blocked shell patterns before
any agent executes a tool call, and records every block/approval decision to the
structured audit log.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path
from typing import Any, Optional

from core.audit_log import log_event


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


SECURITY_CONFIG_FILE = _base_dir() / "config" / "security.json"

ALL_AGENT_TOOLS = (
    "search_code",
    "read_file",
    "edit_file",
    "write_file",
    "list_files",
    "run_command",
    "web_search",
    "create_word_document",
    "delegate_subtask",
)

DEFAULT_BLOCKED_COMMANDS = [
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\brm\s+-rf\s+/\s*$",
    r"\bdel\s+/[sqf\s]+c:\\",
    r"\breg\s+delete\s+hklm\\",
    r"\bshutdown\s+/[sr]",
    r"\bbcdedit\b",
]

DEFAULT_POLICY: dict[str, Any] = {
    "enforce_sandbox": True,
    "require_approval_for_risky": False,
    "risky_tools": ["run_command", "write_file", "edit_file"],
    "allowed_paths": [],
    "blocked_command_patterns": list(DEFAULT_BLOCKED_COMMANDS),
    "max_concurrent_agents": 4,
}


class SecurityPolicy:
    _instance: Optional["SecurityPolicy"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, config_file: Path = SECURITY_CONFIG_FILE) -> None:
        self._config_file = config_file
        self._lock = threading.RLock()
        self._policy = self._load()

    @classmethod
    def get_instance(cls) -> "SecurityPolicy":
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self) -> dict[str, Any]:
        merged = dict(DEFAULT_POLICY)
        merged["risky_tools"] = list(DEFAULT_POLICY["risky_tools"])
        merged["allowed_paths"] = list(DEFAULT_POLICY["allowed_paths"])
        merged["blocked_command_patterns"] = list(DEFAULT_POLICY["blocked_command_patterns"])
        if self._config_file.is_file():
            try:
                raw = json.loads(self._config_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged.update(raw)
            except Exception:
                pass
        return merged

    def get_policy(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._policy))

    def update_policy(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            cur = dict(self._policy)
            if "enforce_sandbox" in patch:
                cur["enforce_sandbox"] = bool(patch["enforce_sandbox"])
            if "require_approval_for_risky" in patch:
                cur["require_approval_for_risky"] = bool(patch["require_approval_for_risky"])
            if "risky_tools" in patch and isinstance(patch["risky_tools"], list):
                cur["risky_tools"] = [str(t).strip() for t in patch["risky_tools"] if str(t).strip()]
            if "allowed_paths" in patch and isinstance(patch["allowed_paths"], list):
                cur["allowed_paths"] = [str(p).strip() for p in patch["allowed_paths"] if str(p).strip()]
            if "blocked_command_patterns" in patch and isinstance(patch["blocked_command_patterns"], list):
                cur["blocked_command_patterns"] = [
                    str(p).strip() for p in patch["blocked_command_patterns"] if str(p).strip()
                ]
            if "max_concurrent_agents" in patch:
                try:
                    cur["max_concurrent_agents"] = max(1, min(16, int(patch["max_concurrent_agents"])))
                except (TypeError, ValueError):
                    pass
            self._policy = cur
            self._config_file.parent.mkdir(parents=True, exist_ok=True)
            self._config_file.write_text(json.dumps(cur, indent=2), encoding="utf-8")
        log_event(category="security", actor="user", action="update_policy", status="ok",
                  detail=f"enforce_sandbox={cur['enforce_sandbox']}, max_concurrent={cur['max_concurrent_agents']}")
        return self.get_policy()

    def _path_allowed(self, target: Path, roots: list[str]) -> bool:
        if not roots:
            return True
        try:
            resolved = target.resolve()
        except OSError:
            resolved = target
        for r in roots:
            try:
                root_p = Path(r).expanduser().resolve()
                if resolved == root_p or resolved.is_relative_to(root_p):
                    return True
            except Exception:
                continue
        return False

    def evaluate_tool(
        self,
        *,
        agent_name: str,
        tool_name: str,
        args: dict[str, Any],
        allowed_tools: Optional[list[str]] = None,
        agent_allowed_paths: Optional[list[str]] = None,
        agent_blocked_commands: Optional[list[str]] = None,
        resolved_path: Optional[Path] = None,
    ) -> tuple[bool, str]:
        """Return (allowed, reason). Records blocked decisions in AuditLog."""
        t = (tool_name or "").strip().lower()
        policy = self.get_policy()

        # 1. Per-agent tool RBAC allow-list
        if allowed_tools and "*" not in allowed_tools:
            allowed_norm = {str(x).strip().lower() for x in allowed_tools}
            if t not in allowed_norm:
                msg = f"Security policy blocked '{tool_name}': not allowed for agent '{agent_name}'."
                log_event(category="security", actor=agent_name, action=f"block_tool:{t}",
                          status="blocked", detail=msg)
                return False, msg

        if not policy.get("enforce_sandbox", True):
            return True, ""

        # 2. Shell command denylist
        if t == "run_command":
            cmd = str(args.get("command", ""))
            patterns = list(policy.get("blocked_command_patterns") or []) + list(agent_blocked_commands or [])
            for pat in patterns:
                if not pat:
                    continue
                try:
                    matched = bool(re.search(pat, cmd, re.IGNORECASE))
                except re.error:
                    matched = pat.lower() in cmd.lower()
                if matched:
                    msg = f"Security policy blocked dangerous command matching '{pat}'."
                    log_event(category="security", actor=agent_name, action="block_command",
                              status="blocked", detail=f"{msg} cmd={cmd[:180]}")
                    return False, msg

        # 3. Directory sandbox for filesystem tools
        if t in ("read_file", "write_file", "edit_file", "replace_file_content", "list_files", "search_code", "grep"):
            if resolved_path is not None:
                global_roots = list(policy.get("allowed_paths") or [])
                if global_roots and not self._path_allowed(resolved_path, global_roots):
                    msg = f"Security policy blocked path '{resolved_path}': outside global allowed paths."
                    log_event(category="security", actor=agent_name, action=f"block_path:{t}",
                              status="blocked", detail=msg)
                    return False, msg
                if agent_allowed_paths and not self._path_allowed(resolved_path, agent_allowed_paths):
                    msg = f"Security policy blocked path '{resolved_path}': outside '{agent_name}' sandbox."
                    log_event(category="security", actor=agent_name, action=f"block_path:{t}",
                              status="blocked", detail=msg)
                    return False, msg

        return True, ""
