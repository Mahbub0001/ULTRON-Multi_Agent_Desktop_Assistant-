"""
Multi-provider LLM router for ULTRON.

Supports Gemini, FreeLLMAPI (self-hosted :3001/v1 or desktop :31415/v1),
OpenAI, OpenRouter, Groq, Anthropic, Ollama, LM Studio, and arbitrary
OpenAI-compatible endpoints. Secrets live in `SecretVault` (encrypted at rest);
metadata lives in `config/providers.json`.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

import requests

from core.audit_log import log_event
from core.secret_vault import SecretVault, mask_secret


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


PROVIDERS_FILE = _base_dir() / "config" / "providers.json"

DEFAULT_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "gemini",
        "name": "Google Gemini",
        "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"],
        "requires_key": True,
        "enabled": True,
        "description": "Primary voice & multimodal engine (Gemini Live + REST).",
    },
    {
        "id": "freellmapi",
        "name": "FreeLLMAPI",
        "kind": "openai",
        "base_url": "http://localhost:3001/v1",
        "default_model": "auto",
        "models": ["auto", "auto:fast", "auto:smart", "auto:reliable"],
        "requires_key": True,
        "enabled": True,
        "description": "Unified free-tier AI router (local :3001/v1 or desktop :31415/v1). Use your FreeLLMAPI unified key.",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        "requires_key": True,
        "enabled": True,
        "description": "Official OpenAI Chat Completions API.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "models": [
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemini-2.0-flash-exp:free",
            "deepseek/deepseek-chat-v3-0324:free",
            "anthropic/claude-3.5-sonnet",
        ],
        "requires_key": True,
        "enabled": True,
        "description": "Multi-model marketplace with free and paid tiers.",
    },
    {
        "id": "groq",
        "name": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen-qwq-32b"],
        "requires_key": True,
        "enabled": True,
        "description": "Ultra-fast inference via OpenAI-compatible API.",
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-3-5-sonnet-latest",
        "models": ["claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
        "requires_key": True,
        "enabled": True,
        "description": "Anthropic Messages API for coding and deep reasoning.",
    },
    {
        "id": "ollama",
        "name": "Ollama (Local)",
        "kind": "ollama",
        "base_url": "http://localhost:11434",
        "default_model": "llama3.2",
        "models": ["llama3.2", "qwen2.5-coder", "mistral", "deepseek-r1"],
        "requires_key": False,
        "enabled": True,
        "description": "Fully offline local LLM runner (no API key needed).",
    },
]

_COOLDOWN_SEC = 180.0


def _estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4) if text else 0


class ProviderManager:
    _instance: Optional["ProviderManager"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, config_file: Path = PROVIDERS_FILE, vault: Optional[SecretVault] = None) -> None:
        self._config_file = config_file
        self._vault = vault or SecretVault.get_instance()
        self._lock = threading.RLock()
        self._cooldowns: dict[str, float] = {}
        self._data = self._load()

    @classmethod
    def get_instance(cls) -> "ProviderManager":
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self) -> dict[str, Any]:
        default_state = {
            "active_provider": "gemini",
            "fallback_chain": ["freellmapi", "openrouter", "groq", "ollama"],
            "providers": [json.loads(json.dumps(p)) for p in DEFAULT_PROVIDERS],
        }
        if not self._config_file.is_file():
            return default_state
        try:
            raw = json.loads(self._config_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("providers"), list):
                existing_ids = {p.get("id") for p in raw["providers"] if isinstance(p, dict)}
                merged_providers = list(raw["providers"])
                for dp in DEFAULT_PROVIDERS:
                    if dp["id"] not in existing_ids:
                        merged_providers.append(json.loads(json.dumps(dp)))
                raw["providers"] = merged_providers
                raw.setdefault("active_provider", "gemini")
                raw.setdefault("fallback_chain", ["freellmapi", "openrouter", "groq", "ollama"])
                return raw
        except Exception:
            pass
        return default_state

    def _save_locked(self) -> None:
        self._config_file.parent.mkdir(parents=True, exist_ok=True)
        self._config_file.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    def list_public(self) -> dict[str, Any]:
        """Return providers safe for UI display (API keys masked, never raw)."""
        with self._lock:
            active = self._data.get("active_provider", "gemini")
            fallback = list(self._data.get("fallback_chain", []))
            providers = []
            now = time.monotonic()
            for p in self._data.get("providers", []):
                pid = p["id"]
                secret = self._vault.get(pid)
                providers.append({
                    **p,
                    "has_key": bool(secret),
                    "masked_key": mask_secret(secret),
                    "cooling_down": self._cooldowns.get(pid, 0.0) > now,
                })
        return {
            "active_provider": active,
            "fallback_chain": fallback,
            "vault_encrypted": self._vault.encrypted,
            "providers": providers,
        }

    def get_provider(self, provider_id: str) -> Optional[dict[str, Any]]:
        pid = (provider_id or "").strip().lower()
        with self._lock:
            if not pid or pid == "default":
                pid = self._data.get("active_provider", "gemini")
            for p in self._data.get("providers", []):
                if p.get("id", "").lower() == pid:
                    return dict(p)
        return None

    def upsert_provider(self, payload: dict[str, Any]) -> dict[str, Any]:
        pid = str(payload.get("id") or "").strip().lower().replace(" ", "_")
        if not pid:
            raise ValueError("Provider id is required.")
        kind = str(payload.get("kind") or "openai").strip().lower()
        if kind not in ("gemini", "openai", "anthropic", "ollama"):
            kind = "openai"
        with self._lock:
            providers = list(self._data.get("providers", []))
            idx = next((i for i, p in enumerate(providers) if p["id"] == pid), None)
            base = dict(providers[idx]) if idx is not None else {
                "id": pid,
                "name": pid,
                "kind": kind,
                "base_url": "",
                "default_model": "auto",
                "models": ["auto"],
                "requires_key": kind != "ollama",
                "enabled": True,
                "description": "Custom OpenAI-compatible provider.",
            }
            for key in ("name", "kind", "base_url", "default_model", "description"):
                if key in payload and payload[key] is not None:
                    base[key] = str(payload[key]).strip()
            if "requires_key" in payload:
                base["requires_key"] = bool(payload["requires_key"])
            if "enabled" in payload:
                base["enabled"] = bool(payload["enabled"])
            if "models" in payload and isinstance(payload["models"], list):
                base["models"] = [str(m).strip() for m in payload["models"] if str(m).strip()]
            if idx is not None:
                providers[idx] = base
            else:
                providers.append(base)
            self._data["providers"] = providers
            self._save_locked()
        if "api_key" in payload and payload["api_key"] is not None:
            raw_key = str(payload["api_key"]).strip()
            # Ignore empty placeholder when user leaves masked field untouched
            if raw_key and "••••" not in raw_key:
                self._vault.set(pid, raw_key)
                if pid == "gemini":
                    try:
                        from memory.config_manager import save_api_keys
                        save_api_keys(raw_key)
                        from core import gemini
                        gemini.api_key(refresh=True)
                    except Exception:
                        pass
        log_event(category="system", actor="user", action="upsert_provider", provider=pid,
                  status="ok", detail=f"Configured provider '{base['name']}' ({base['kind']})")
        return self.list_public()

    def set_api_key(self, provider_id: str, api_key: str) -> dict[str, Any]:
        pid = provider_id.strip().lower()
        self._vault.set(pid, api_key)
        if pid == "gemini" and api_key.strip():
            try:
                from memory.config_manager import save_api_keys
                save_api_keys(api_key)
                from core import gemini
                gemini.api_key(refresh=True)
            except Exception:
                pass
        log_event(category="security", actor="user", action="update_api_key", provider=pid,
                  status="ok", detail=f"API key {'saved' if api_key.strip() else 'cleared'} in encrypted vault")
        return self.list_public()

    def delete_provider(self, provider_id: str) -> bool:
        pid = provider_id.strip().lower()
        builtin_ids = {p["id"] for p in DEFAULT_PROVIDERS}
        if pid in builtin_ids:
            raise ValueError("Built-in providers cannot be deleted; disable them instead.")
        with self._lock:
            before = len(self._data.get("providers", []))
            self._data["providers"] = [p for p in self._data.get("providers", []) if p["id"] != pid]
            removed = len(self._data["providers"]) < before
            if removed:
                self._data["fallback_chain"] = [x for x in self._data.get("fallback_chain", []) if x != pid]
                if self._data.get("active_provider") == pid:
                    self._data["active_provider"] = "gemini"
                self._save_locked()
        if removed:
            self._vault.delete(pid)
        return removed

    def set_routing(self, active_provider: str, fallback_chain: Optional[list[str]] = None) -> dict[str, Any]:
        with self._lock:
            ids = {p["id"] for p in self._data.get("providers", [])}
            ap = active_provider.strip().lower()
            if ap in ids:
                self._data["active_provider"] = ap
            if fallback_chain is not None:
                self._data["fallback_chain"] = [x.strip().lower() for x in fallback_chain if x.strip().lower() in ids]
            self._save_locked()
        return self.list_public()

    def _call_single(
        self,
        provider: dict[str, Any],
        prompt: str,
        *,
        system_instruction: str = "",
        model: str = "",
        timeout_s: float = 60.0,
        actor: str = "agent",
    ) -> str:
        pid = provider["id"]
        kind = provider.get("kind", "openai")
        base_url = (provider.get("base_url") or "").rstrip("/")
        use_model = (model or provider.get("default_model") or "").strip()
        api_key = self._vault.get(pid)

        if provider.get("requires_key", True) and not api_key:
            raise RuntimeError(f"No API key configured for '{provider.get('name', pid)}'")

        t0 = time.monotonic()
        if kind == "gemini":
            from core import gemini
            tier = use_model if use_model else gemini.REASONING
            full_prompt = f"{system_instruction}\n\n{prompt}".strip() if system_instruction else prompt
            text = gemini.text(full_prompt, tier=tier, timeout_ms=int(timeout_s * 1000), key=api_key)
            if not text:
                raise RuntimeError("Gemini returned empty response")
            latency = (time.monotonic() - t0) * 1000
            log_event(category="llm", actor=actor, action="complete", provider=pid, model=use_model or "gemini-ladder",
                      tokens_in=_estimate_tokens(full_prompt), tokens_out=_estimate_tokens(text),
                      latency_ms=latency, status="ok")
            return text

        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        if kind == "ollama":
            url = f"{base_url}/api/chat"
            resp = requests.post(
                url,
                json={"model": use_model or "llama3.2", "messages": messages, "stream": False},
                timeout=timeout_s,
            )
            resp.raise_for_status()
            text = (resp.json().get("message", {}).get("content") or "").strip()
            latency = (time.monotonic() - t0) * 1000
            log_event(category="llm", actor=actor, action="complete", provider=pid, model=use_model,
                      tokens_in=_estimate_tokens(prompt), tokens_out=_estimate_tokens(text),
                      latency_ms=latency, status="ok")
            return text

        if kind == "anthropic":
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload: dict[str, Any] = {
                "model": use_model or "claude-3-5-sonnet-latest",
                "max_tokens": 2048,
                "messages": [{"role": "user", "content": prompt}],
            }
            if system_instruction:
                payload["system"] = system_instruction
            resp = requests.post(f"{base_url}/messages", headers=headers, json=payload, timeout=timeout_s)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content") or []
            text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
            usage = data.get("usage") or {}
            latency = (time.monotonic() - t0) * 1000
            log_event(
                category="llm", actor=actor, action="complete", provider=pid, model=use_model,
                tokens_in=int(usage.get("input_tokens") or _estimate_tokens(prompt)),
                tokens_out=int(usage.get("output_tokens") or _estimate_tokens(text)),
                latency_ms=latency, status="ok",
            )
            return text

        # OpenAI-compatible (FreeLLMAPI, OpenAI, OpenRouter, Groq, LM Studio, custom)
        endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": use_model or "auto",
            "messages": messages,
            "stream": False,
        }
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or [{}]
        text = ((choices[0].get("message") or {}).get("content") or "").strip()
        usage = data.get("usage") or {}
        latency = (time.monotonic() - t0) * 1000
        log_event(
            category="llm", actor=actor, action="complete", provider=pid,
            model=str(data.get("model") or use_model),
            tokens_in=int(usage.get("prompt_tokens") or _estimate_tokens(prompt)),
            tokens_out=int(usage.get("completion_tokens") or _estimate_tokens(text)),
            latency_ms=latency, status="ok",
        )
        return text

    def complete(
        self,
        prompt: str,
        *,
        provider_id: str = "default",
        model: str = "",
        system_instruction: str = "",
        timeout_s: float = 60.0,
        actor: str = "agent",
    ) -> str:
        """Complete a prompt via the requested provider with automatic fallback."""
        with self._lock:
            active = self._data.get("active_provider", "gemini")
            fallback = list(self._data.get("fallback_chain", []))
            primary_id = active if not provider_id or provider_id == "default" else provider_id.strip().lower()
            order = [primary_id] + [fid for fid in fallback if fid != primary_id]

        now = time.monotonic()
        errors: list[str] = []
        for idx, pid in enumerate(order):
            prov = self.get_provider(pid)
            if not prov or not prov.get("enabled", True):
                continue
            if self._cooldowns.get(pid, 0.0) > now and idx > 0:
                continue
            use_model = model if idx == 0 else ""
            try:
                return self._call_single(
                    prov, prompt,
                    system_instruction=system_instruction,
                    model=use_model,
                    timeout_s=timeout_s,
                    actor=actor,
                )
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "rate" in msg.lower() or "quota" in msg.lower():
                    self._cooldowns[pid] = time.monotonic() + _COOLDOWN_SEC
                errors.append(f"{pid}: {msg[:140]}")
                log_event(category="llm", actor=actor, action="complete_failed", provider=pid,
                          model=use_model or prov.get("default_model", ""), status="warn", detail=msg[:240])
        raise RuntimeError("All LLM providers failed — " + " | ".join(errors or ["no enabled providers"]))

    def test_provider(self, provider_id: str) -> dict[str, Any]:
        prov = self.get_provider(provider_id)
        if not prov:
            return {"ok": False, "error": f"Unknown provider '{provider_id}'"}
        t0 = time.monotonic()
        try:
            reply = self._call_single(
                prov, "Reply with the single word: OK",
                timeout_s=20.0, actor="provider_test",
            )
            return {
                "ok": True,
                "provider": prov["id"],
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "sample": reply[:120],
            }
        except Exception as exc:
            return {"ok": False, "provider": prov["id"], "error": str(exc)[:260]}

    def fetch_models(self, provider_id: str) -> dict[str, Any]:
        prov = self.get_provider(provider_id)
        if not prov:
            return {"ok": False, "models": [], "error": "Unknown provider"}
        kind = prov.get("kind", "openai")
        base_url = (prov.get("base_url") or "").rstrip("/")
        api_key = self._vault.get(prov["id"])
        try:
            if kind == "ollama":
                r = requests.get(f"{base_url}/api/tags", timeout=8)
                r.raise_for_status()
                models = [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
                return {"ok": True, "models": models}
            if kind == "openai":
                headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
                r = requests.get(f"{base_url}/models", headers=headers, timeout=10)
                r.raise_for_status()
                data = r.json().get("data", [])
                models = [m.get("id", "") for m in data if isinstance(m, dict) and m.get("id")][:60]
                return {"ok": True, "models": models or prov.get("models", [])}
            return {"ok": True, "models": prov.get("models", [])}
        except Exception as exc:
            return {"ok": False, "models": prov.get("models", []), "error": str(exc)[:200]}
