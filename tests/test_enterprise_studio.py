"""Tests for ULTRON v2.0 Enterprise Studio modules, React bridge, and REST API."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent.parent
if str(root) not in sys.path:
    sys.path.insert(0, str(root))

from core import confirm as confirm_gate
from core.agent_town import AgentState, AgentTownManager
from core.audit_log import AuditLog
from core.provider_manager import ProviderManager
from core.secret_vault import SecretVault, mask_secret
from core.security import SecurityPolicy
from core.workflows import WorkflowEngine


class TestSecretVault(unittest.TestCase):
    def test_encrypt_roundtrip_mask_and_rotate(self):
        with tempfile.TemporaryDirectory() as tmp:
            v = SecretVault(Path(tmp) / "vault.enc", Path(tmp) / ".key")
            v.set("freellmapi", "freellmapi-super-secret-123456")
            self.assertEqual(v.get("freellmapi"), "freellmapi-super-secret-123456")
            masked = v.list_masked()["freellmapi"]["masked"]
            self.assertNotIn("super-secret", masked)
            self.assertIn("••••", masked)
            rot = v.rotate_key()
            self.assertTrue(rot["ok"])
            self.assertEqual(v.get("freellmapi"), "freellmapi-super-secret-123456")
            self.assertEqual(mask_secret("abc"), "•••")


class TestAuditAndSecurity(unittest.TestCase):
    def test_audit_record_filter_stats_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit = AuditLog(Path(tmp) / "events.jsonl")
            audit.record(category="llm", actor="Alice", action="complete", provider="freellmapi", model="auto", tokens_in=50, tokens_out=80, latency_ms=120, status="ok")
            audit.record(category="security", actor="Bob", action="block_command", status="blocked", detail="format c:")
            rows = audit.query(category="llm")
            self.assertEqual(len(rows), 1)
            stats = audit.stats()
            self.assertEqual(stats["total_events"], 2)
            self.assertEqual(stats["blocked_count"], 1)
            self.assertEqual(stats["total_tokens"], 130)
            self.assertIn("freellmapi", audit.export_csv(category="llm"))

    def test_security_policy_blocks_tools_commands_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            pol = SecurityPolicy(Path(tmp) / "sec.json")
            allowed_dir = Path(tmp) / "safe"
            allowed_dir.mkdir()
            ok, _ = pol.evaluate_tool(agent_name="Researcher", tool_name="run_command", args={"command": "dir"}, allowed_tools=["read_file"])
            self.assertFalse(ok)
            ok, _ = pol.evaluate_tool(agent_name="Ops", tool_name="run_command", args={"command": "format C:"})
            self.assertFalse(ok)
            ok, _ = pol.evaluate_tool(agent_name="Ops", tool_name="read_file", args={}, agent_allowed_paths=[str(allowed_dir)], resolved_path=Path(tmp) / "outside.txt")
            self.assertFalse(ok)
            ok, _ = pol.evaluate_tool(agent_name="Ops", tool_name="read_file", args={}, agent_allowed_paths=[str(allowed_dir)], resolved_path=allowed_dir / "ok.txt")
            self.assertTrue(ok)


class TestProviderManager(unittest.TestCase):
    def test_freellmapi_preset_and_custom_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = SecretVault(Path(tmp) / "vault.enc", Path(tmp) / ".key")
            pm = ProviderManager(Path(tmp) / "providers.json", vault=vault)
            pub = pm.list_public()
            ids = [p["id"] for p in pub["providers"]]
            self.assertIn("freellmapi", ids)
            self.assertIn("gemini", ids)
            pm.set_api_key("freellmapi", "freellmapi-test-key-9999")
            pub2 = pm.list_public()
            free = next(p for p in pub2["providers"] if p["id"] == "freellmapi")
            self.assertTrue(free["has_key"])
            self.assertNotIn("test-key", free["masked_key"])
            pm.upsert_provider({"id": "lmstudio", "name": "LM Studio", "kind": "openai", "base_url": "http://localhost:1234/v1", "default_model": "qwen2.5", "requires_key": False})
            self.assertIsNotNone(pm.get_provider("lmstudio"))
            self.assertTrue(pm.delete_provider("lmstudio"))


class TestCustomAgentsAndWorkflows(unittest.TestCase):
    def test_create_duplicate_update_delete_custom_agent(self):
        mgr = AgentTownManager.get_instance()
        created = mgr.create_agent({
            "name": "TempTesterAgent",
            "role": "QA Engineer",
            "color": "#10b981",
            "avatar_icon": "shield",
            "provider_id": "freellmapi",
            "model": "auto:smart",
            "allowed_tools": ["read_file", "search_code"],
            "memory_scope": "shared",
        })
        try:
            self.assertEqual(created.provider_id, "freellmapi")
            self.assertEqual(created.memory_scope, "shared")
            dup = mgr.duplicate_agent(created.id)
            try:
                self.assertIn("TempTesterAgent", dup.name)
                upd = mgr.update_agent(created.id, {"role": "Senior QA"})
                self.assertEqual(upd.role, "Senior QA")
            finally:
                mgr.delete_agent(dup.id)
        finally:
            mgr.delete_agent(created.id)

    def test_workflow_dag_execution(self):
        import core.gemini as gemini
        orig = gemini.text
        gemini.text = lambda *_a, **_kw: '{"final_answer": "step output ok"}'
        try:
            with tempfile.TemporaryDirectory() as tmp:
                wf = WorkflowEngine(Path(tmp) / "wf.json")
                mgr = AgentTownManager.get_instance()
                run = wf.start_run("parallel-audit", "Check ULTRON health", mgr, async_exec=False)
                self.assertEqual(run["status"], "completed")
                self.assertEqual(run["steps"]["combined_report"]["status"], "completed")
        finally:
            gemini.text = orig


class TestApprovalQueueAndBridge(unittest.TestCase):
    def test_approval_queue_resolve_by_id(self):
        ran = []
        confirm_gate.request("t1", "Delete test", "detail", lambda: (ran.append(True) or "done"), allow_headless=True)
        pending = confirm_gate.list_pending()
        self.assertTrue(len(pending) >= 1)
        target_id = pending[-1]["id"]
        res = confirm_gate.resolve_by_id(target_id, False)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(ran, [])

    def test_jarvis_ui_bridge_and_api_routes(self):
        from fastapi.testclient import TestClient
        from ui import JarvisUI

        ui = JarvisUI("face.png")
        ui.write_log("SYS: test message")
        ui.set_state("SPEAKING")
        ui.set_audio_level(0.75)
        client = TestClient(ui.dashboard.app)

        r = client.get("/api/studio/health")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

        m = client.get("/api/avatar/mesh")
        self.assertEqual(m.status_code, 200)
        self.assertIn("verts", m.json())
        self.assertIn("landmarks", m.json())

        p = client.get("/api/providers")
        self.assertEqual(p.status_code, 200)
        self.assertTrue(any(x["id"] == "freellmapi" for x in p.json()["providers"]))

        a = client.get("/api/agents")
        self.assertEqual(a.status_code, 200)
        self.assertGreaterEqual(len(a.json()["agents"]), 4)


if __name__ == "__main__":
    unittest.main()
