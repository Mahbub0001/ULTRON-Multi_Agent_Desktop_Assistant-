"""
Encrypted local secret vault for provider API keys and sensitive tokens.

Uses Fernet (AES-128-CBC + HMAC-SHA256 via `cryptography`) stored in
`data/vault.enc` with the master key in `data/.vault.key`. Neither file is
tracked by git. Legacy `gemini_api_key` in `config/api_keys.json` is read as
a transparent fallback so existing installs keep working without migration.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Optional

try:
    from cryptography.fernet import Fernet, InvalidToken
    _HAS_FERNET = True
except ImportError:
    Fernet = None  # type: ignore[assignment]
    InvalidToken = Exception  # type: ignore[assignment]
    _HAS_FERNET = False


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = _base_dir()
VAULT_DIR = BASE_DIR / "data"
VAULT_FILE = VAULT_DIR / "vault.enc"
KEY_FILE = VAULT_DIR / ".vault.key"
LEGACY_API_KEYS = BASE_DIR / "config" / "api_keys.json"


def mask_secret(value: str) -> str:
    """Return a non-reversible display mask like 'sk-••••abcd'."""
    s = (value or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "•" * len(s)
    return f"{s[:3]}••••{s[-4:]}"


class SecretVault:
    _instance: Optional["SecretVault"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, vault_file: Path = VAULT_FILE, key_file: Path = KEY_FILE) -> None:
        self._vault_file = vault_file
        self._key_file = key_file
        self._lock = threading.RLock()
        self._cache: Optional[dict[str, str]] = None

    @classmethod
    def get_instance(cls) -> "SecretVault":
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @property
    def encrypted(self) -> bool:
        return _HAS_FERNET

    def _ensure_key(self) -> bytes:
        self._key_file.parent.mkdir(parents=True, exist_ok=True)
        if self._key_file.is_file():
            raw = self._key_file.read_bytes().strip()
            if raw:
                return raw
        key = Fernet.generate_key()
        self._key_file.write_bytes(key)
        try:
            os.chmod(self._key_file, 0o600)
        except OSError:
            pass
        return key

    def _load_locked(self) -> dict[str, str]:
        if self._cache is not None:
            return self._cache
        data: dict[str, str] = {}
        if self._vault_file.is_file():
            raw = self._vault_file.read_bytes()
            if raw:
                try:
                    if _HAS_FERNET:
                        f = Fernet(self._ensure_key())
                        decoded = f.decrypt(raw).decode("utf-8")
                    else:
                        decoded = raw.decode("utf-8")
                    parsed = json.loads(decoded)
                    if isinstance(parsed, dict):
                        data = {str(k): str(v) for k, v in parsed.items()}
                except (InvalidToken, ValueError, OSError):
                    data = {}
        self._cache = data
        return data

    def _save_locked(self, data: dict[str, str]) -> None:
        self._vault_file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data).encode("utf-8")
        if _HAS_FERNET:
            f = Fernet(self._ensure_key())
            out = f.encrypt(payload)
        else:
            out = payload
        tmp = self._vault_file.with_suffix(".tmp")
        tmp.write_bytes(out)
        tmp.replace(self._vault_file)
        try:
            os.chmod(self._vault_file, 0o600)
        except OSError:
            pass
        self._cache = dict(data)

    def get(self, name: str, default: str = "") -> str:
        key = (name or "").strip()
        if not key:
            return default
        with self._lock:
            val = self._load_locked().get(key)
            if val:
                return val
        # Transparent fallback for legacy Gemini key stored before vault existed.
        if key in ("gemini", "gemini_api_key") and LEGACY_API_KEYS.is_file():
            try:
                cfg = json.loads(LEGACY_API_KEYS.read_text(encoding="utf-8"))
                legacy = str(cfg.get("gemini_api_key") or "").strip()
                if legacy and not legacy.startswith("YOUR_"):
                    return legacy
            except Exception:
                pass
        return default

    def set(self, name: str, value: str) -> None:
        key = (name or "").strip()
        if not key:
            raise ValueError("Secret name cannot be empty.")
        clean = (value or "").strip()
        with self._lock:
            data = dict(self._load_locked())
            if clean:
                data[key] = clean
            else:
                data.pop(key, None)
            self._save_locked(data)

    def delete(self, name: str) -> bool:
        key = (name or "").strip()
        with self._lock:
            data = dict(self._load_locked())
            if key not in data:
                return False
            del data[key]
            self._save_locked(data)
            return True

    def list_masked(self) -> dict[str, dict[str, object]]:
        with self._lock:
            data = dict(self._load_locked())
        out: dict[str, dict[str, object]] = {
            k: {"has_key": bool(v), "masked": mask_secret(v), "source": "vault"}
            for k, v in data.items()
        }
        if "gemini" not in out:
            legacy = self.get("gemini")
            if legacy:
                out["gemini"] = {"has_key": True, "masked": mask_secret(legacy), "source": "legacy_config"}
        return out

    def rotate_key(self) -> dict[str, object]:
        """Re-encrypt all stored secrets under a freshly generated Fernet key."""
        if not _HAS_FERNET:
            return {"ok": False, "error": "cryptography package not installed"}
        with self._lock:
            data = dict(self._load_locked())
            new_key = Fernet.generate_key()
            self._key_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_key = self._key_file.with_suffix(".key.tmp")
            tmp_key.write_bytes(new_key)
            tmp_key.replace(self._key_file)
            self._save_locked(data)
            return {"ok": True, "reencrypted_count": len(data)}
