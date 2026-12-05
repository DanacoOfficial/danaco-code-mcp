# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_mcp_guard.py
# Responsibility:   Testy mcp_guard.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy mcp_guard: check_path (.., dowiązania, ścieżki względne), filter_paths, mask, dziennik decyzji, źródło listy chronionej."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import mcp_guard


class GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / "ok").mkdir()
        (self.root / "ok" / "file.txt").write_text("jawny", encoding="utf-8")
        (self.root / "private").mkdir()
        (self.root / "private" / "data.txt").write_text("tajne", encoding="utf-8")
        (self.root / "innocent").symlink_to(self.root / "private")
        (self.root / "file-link.txt").symlink_to(self.root / "private" / "data.txt")
        self.audit = self.root / "audit.jsonl"
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(self.root / "private"),
                                                "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.audit)})
        self.env.start()
        mcp_guard._WARNED["guard_source"] = False

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def denied(self, path: str, cwd: str | None = None) -> bool:
        try:
            mcp_guard.check_path("read", path, cwd=cwd)
        except mcp_guard.PolicyDenied:
            return True
        return False

    def test_allowed_path_returns_resolved_path(self):
        self.assertEqual(mcp_guard.check_path("read", str(self.root / "ok" / "file.txt")), str(self.root / "ok" / "file.txt"))

    def test_protected_directory_and_file_denied(self):
        self.assertTrue(self.denied(str(self.root / "private")))
        self.assertTrue(self.denied(str(self.root / "private" / "data.txt")))
        self.assertTrue(self.denied(str(self.root / "private" / "missing" / "new.txt")))

    def test_dotdot_resolving_to_protected_denied(self):
        self.assertTrue(self.denied(str(self.root / "ok" / ".." / "private" / "data.txt")))
        self.assertFalse(self.denied(str(self.root / "ok" / ".." / "ok" / "file.txt")))

    def test_symlink_to_protected_directory_and_file_denied(self):
        self.assertTrue(self.denied(str(self.root / "innocent")))
        self.assertTrue(self.denied(str(self.root / "innocent" / "data.txt")))
        self.assertTrue(self.denied(str(self.root / "file-link.txt")))

    def test_relative_path_resolving_to_protected_denied(self):
        self.assertTrue(self.denied("../private/data.txt", cwd=str(self.root / "ok")))
        self.assertTrue(self.denied("private", cwd=str(self.root)))
        self.assertFalse(self.denied("file.txt", cwd=str(self.root / "ok")))

    def test_invalid_paths_denied(self):
        for value in ("", "   ", "a\x00b", None, 5):
            with self.subTest(value=value):
                self.assertTrue(self.denied(value))  # type: ignore[arg-type]

    def test_gnupg_segment_always_protected(self):
        self.assertTrue(self.denied(str(self.root / "ok" / ".gnupg" / "key")))

    def test_secrets_guard_paths_denied(self):
        info = mcp_guard.status()
        if info["source"] != "secrets_guard":
            self.skipTest("secrets_guard niedostępny w tym środowisku: " + info["reason"])
        for path in (self.root / ".sekrety" / "token.txt", self.root / ".ssh" / "id_ed25519", self.root / "key.pem"):
            with self.subTest(path=path):
                self.assertTrue(self.denied(str(path)))

    def test_fallback_list_protects_default_segments_and_reports(self):
        saved = dict(mcp_guard._STATE)
        try:
            mcp_guard._STATE.update({"loaded": True, "module": None, "source": "", "reason": "test: brak modułu"})
            info = mcp_guard.status()
            self.assertEqual((info["source"], info["reason"]), ("fallback", "test: brak modułu"))
            for segment in (".sekrety", ".ssh", ".gnupg"):
                self.assertTrue(self.denied(str(self.root / "ok" / segment / "x")), segment)
            self.assertFalse(self.denied(str(self.root / "ok" / "file.txt")))
        finally:
            mcp_guard._STATE.clear()
            mcp_guard._STATE.update(saved)

    def test_filter_and_partition(self):
        paths = [str(self.root / "ok" / "file.txt"), str(self.root / "private" / "data.txt"), str(self.root / "innocent" / "data.txt")]
        self.assertEqual(mcp_guard.filter_paths(paths), [paths[0]])
        self.assertEqual(mcp_guard.partition_paths(paths), ([paths[0]], 2))

    def test_audit_records_decision_without_content(self):
        self.denied(str(self.root / "private" / "data.txt"))
        mcp_guard.check_path("write", str(self.root / "ok" / "new.txt"), tool="danaco_write")
        events = [json.loads(line) for line in self.audit.read_text(encoding="utf-8").splitlines()]
        decisions = [(e["decision"], e["op"]) for e in events if e.get("event") == "path"]
        self.assertEqual(decisions, [("deny", "read"), ("allow", "write")])
        self.assertTrue(any(e.get("event") == "guard_source" for e in events))
        raw = self.audit.read_text(encoding="utf-8")
        self.assertNotIn("tajne", raw)
        self.assertNotIn("data.txt", raw)
        self.assertEqual(oct(self.audit.stat().st_mode & 0o777), "0o600")

    def test_exclusion_globs_cover_protected_inside_root(self):
        patterns = mcp_guard.exclusion_globs(str(self.root))
        self.assertIn("!**/private/**", patterns)
        self.assertIn("!**/.gnupg/**", patterns)
        saved = dict(mcp_guard._STATE)
        try:  # Lista awaryjna ukrywa te same człony, które blokuje is_protected.
            mcp_guard._STATE.update({"loaded": True, "module": None, "source": "", "reason": "test"})
            self.assertTrue({"!**/.ssh/**", "!**/.sekrety/**", "!**/.gnupg/**"} <= set(mcp_guard.exclusion_globs(str(self.root))))
        finally:
            mcp_guard._STATE.clear()
            mcp_guard._STATE.update(saved)


class MaskTests(unittest.TestCase):
    def test_private_key_block(self):
        text = "przed\n-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAB3Nza\nC1rZXk=\n-----END OPENSSH PRIVATE KEY-----\npo"
        self.assertEqual(mcp_guard.mask(text), f"przed\n{mcp_guard.MASK}\npo")

    def test_truncated_private_key_block_masked_to_end(self):
        self.assertEqual(mcp_guard.mask("x\n-----BEGIN RSA PRIVATE KEY-----\nMIIEow"), f"x\n{mcp_guard.MASK}")

    def test_authorization_header_and_bearer(self):
        self.assertEqual(mcp_guard.mask("Authorization: Bearer abc.def.ghi123456"), f"Authorization: {mcp_guard.MASK}")
        self.assertEqual(mcp_guard.mask("curl -H 'X: y' --oauth2-bearer Bearer sk_live_abcdefgh12"),
                         f"curl -H 'X: y' --oauth2-bearer Bearer {mcp_guard.MASK}")

    def test_name_value_pairs_with_credential_fragments(self):
        self.assertEqual(mcp_guard.mask("GITHUB_TOKEN=abcdef1234567890"), f"GITHUB_TOKEN={mcp_guard.MASK}")
        self.assertEqual(mcp_guard.mask('{"api_key": "supersecret-key-value"}'), f'{{"api_key": {mcp_guard.MASK}}}')
        self.assertEqual(mcp_guard.mask("DB_PASSWORD: hunter2hunter2"), f"DB_PASSWORD: {mcp_guard.MASK}")

    def test_known_formats(self):
        for value in ("ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2", "AKIA" + "ABCDEFGHIJKLMNOP",
                      "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk"):
            with self.subTest(value=value):
                self.assertEqual(mcp_guard.mask(f"wartość {value} koniec"), f"wartość {mcp_guard.MASK} koniec")

    def test_no_false_positives_for_control_variables_and_prose(self):
        for text in ("DANACO_CODE_MCP_CORE_BUDGET_TOKENS=0", "DANACO_CODE_MCP_FILES_PATHS_PROTECTED=/a/b:/c", "TOKEN_FILE=/etc/danaco/file",
                     "author=Jan Kowalski", "Zwykły tekst o tokenach i hasłach.", "MAX_TOKENS=4000"):
            with self.subTest(text=text):
                self.assertEqual(mcp_guard.mask(text), text)

    def test_empty_input(self):
        self.assertEqual(mcp_guard.mask(""), "")


class RootTreeTests(unittest.TestCase):
    """Wartość DANACO_CODE_MCP_FILES_PATHS_PROTECTED=/root z plików kont zastępuje reguły permissions Read(//root/**) i Edit(//root/**)."""

    def test_root_tree_denied_for_every_operation(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": "/root", "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.devnull}):
            for operation in ("read", "write", "list", "grep", "stat"):
                for path in ("/root", "/root/notes.txt", "/root/sub/new.txt", "/root/.bashrc"):
                    with self.subTest(operation=operation, path=path), self.assertRaises(mcp_guard.PolicyDenied):
                        mcp_guard.check_path(operation, path)

    def test_other_trees_stay_open(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": "/root", "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.devnull}):
            for path in ("/rootless/file.txt", "/etc/hostname", tempfile.gettempdir()):
                with self.subTest(path=path):
                    self.assertEqual(mcp_guard.check_path("read", path), os.path.realpath(path))


class RemovedPermissionRulesTests(unittest.TestCase):
    """Każda reguła odmowy ścieżki usunięta z settings.json profili ma odpowiednik w mcp_guard (fixture: removed-permission-rules.json)."""

    RULES = json.loads((Path(__file__).resolve().parent / "fixtures" / "removed-permission-rules.json").read_text(encoding="utf-8"))

    @staticmethod
    def sample_path(rule: str) -> str:
        """Konkretna ścieżka objęta regułą `Read(...)`/`Edit(...)`: `//x` to ścieżka bezwzględna, `**/x` – dowolny katalog."""
        pattern = rule[rule.index("(") + 1:-1]
        if pattern.startswith("//"):
            pattern = pattern[1:]
        elif pattern.startswith("**/"):
            pattern = "/srv/project/" + pattern[3:]
        return pattern.replace("/**", "/probe.txt").replace(".env.*", ".env.local")

    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": "/root", "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.devnull})
        patcher.start()
        self.addCleanup(patcher.stop)
        info = mcp_guard.status()
        if info["source"] != "secrets_guard":
            self.skipTest("POMINIĘTO (zależność od /danaco-nexus/danaco-config): secrets_guard niedostępny: " + info["reason"])

    def test_guard_source_is_secrets_guard(self) -> None:
        self.assertEqual(mcp_guard.status()["source"], "secrets_guard", mcp_guard.status()["reason"])

    def test_every_removed_deny_rule_is_denied_by_mcp_guard(self) -> None:
        self.assertGreater(len(self.RULES["path_deny"]), 10)
        for rule in self.RULES["path_deny"]:
            path = self.sample_path(rule)
            with self.subTest(rule=rule, path=path), self.assertRaises(mcp_guard.PolicyDenied):
                mcp_guard.check_path("read", path)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
