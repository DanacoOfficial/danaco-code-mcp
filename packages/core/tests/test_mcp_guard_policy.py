# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_mcp_guard_policy.py
# Responsibility:   Testy polityki ścieżek `mcp_guard` pod kątem mutacji.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy polityki ścieżek `mcp_guard` pod kątem mutacji: odmowa przy błędzie (fail-closed), katalog roboczy przekazywany do
`secrets_guard`, ścieżki względne w zmiennej chronionej, ładowanie guardu, dziennik decyzji i reguły wykluczeń."""
from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import types
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest import mock

MCP = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(MCP))

from danaco_core import mcp_guard

MISSING_MESSAGE = "nie znaleziono secrets_guard.py w katalogach guardów"


def fake_guard(secret: Callable[[str], bool] = lambda _argument: False) -> types.ModuleType:
    module = types.ModuleType("secrets_guard")
    module.DIRECTORY = {"cwd": ""}  # type: ignore[attr-defined]
    module.secret_path = secret  # type: ignore[attr-defined]
    module.__file__ = "/fake/secrets_guard.py"
    return module


@contextlib.contextmanager
def guard_state(module: types.ModuleType | None, reason: str = "") -> Iterator[None]:
    """Stan ładowania guardu podmieniony na moduł próbny (albo na brak modułu) i przywrócony po teście."""
    saved = dict(mcp_guard._STATE)
    mcp_guard._STATE.update({"loaded": True, "module": module, "source": getattr(module, "__file__", ""), "reason": reason})
    try:
        yield
    finally:
        mcp_guard._STATE.clear()
        mcp_guard._STATE.update(saved)


class PolicyCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.audit = self.root / "audit.jsonl"
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.audit), "TMPDIR": str(self.root)})
        patcher.start()
        os.environ.pop("DANACO_CODE_MCP_FILES_PATHS_PROTECTED", None)
        os.environ.pop("DANACO_CODE_MCP_CORE_GUARDS_DIR", None)
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        mcp_guard._WARNED["guard_source"] = False

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.audit.read_text(encoding="utf-8").splitlines()] if self.audit.exists() else []


class FailClosedTests(PolicyCase):
    def test_invalid_paths_are_protected(self):
        for value in ("", "   ", "a\x00b", None, 5):
            with self.subTest(value=value):
                self.assertIs(mcp_guard.is_protected(value), True)  # type: ignore[arg-type]

    def test_exception_from_secrets_guard_denies_access(self):
        def failing(_argument: str) -> bool:
            raise RuntimeError("awaria guardu")

        with guard_state(fake_guard(failing)):
            self.assertIs(mcp_guard.is_protected(str(self.root / "file.txt")), True)
            with self.assertRaises(mcp_guard.PolicyDenied):
                mcp_guard.check_path("read", str(self.root / "file.txt"))

    def test_verdict_of_secrets_guard_is_used_for_both_forms_of_the_path(self):
        seen: list[str] = []

        def record(argument: str) -> bool:
            seen.append(argument)
            return argument.endswith("/")

        with guard_state(fake_guard(record)):
            self.assertIs(mcp_guard.is_protected(str(self.root / "dir")), True)
        self.assertEqual(seen, [str(self.root / "dir"), str(self.root / "dir") + "/"])
        with guard_state(fake_guard(lambda argument: argument == str(self.root / "plain"))):
            self.assertIs(mcp_guard.is_protected(str(self.root / "plain")), True)
            self.assertIs(mcp_guard.is_protected(str(self.root / "other")), False)


class WorkingDirectoryTests(PolicyCase):
    def test_secrets_guard_receives_the_given_or_current_directory(self):
        module = fake_guard()
        with guard_state(module):
            mcp_guard.is_protected("file.txt", cwd="/srv/cwd")
            self.assertEqual(module.DIRECTORY["cwd"], "/srv/cwd")  # type: ignore[attr-defined]
            mcp_guard.is_protected("file.txt")
            self.assertEqual(module.DIRECTORY["cwd"], os.getcwd())  # type: ignore[attr-defined]

    def test_relative_path_is_resolved_against_the_given_directory(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = str(self.root / "private")
        self.assertIs(mcp_guard.is_protected("x.txt", cwd=str(self.root / "private")), True)
        self.assertIs(mcp_guard.is_protected("x.txt", cwd=str(self.root / "open")), False)
        with self.assertRaises(mcp_guard.PolicyDenied):
            mcp_guard.check_path("read", "x.txt", cwd=str(self.root / "private"))
        self.assertEqual(mcp_guard.check_path("read", "x.txt", cwd=str(self.root / "open")), str(self.root / "open" / "x.txt"))

    def test_partition_and_filter_pass_the_directory(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = str(self.root / "private")
        self.assertEqual(mcp_guard.partition_paths(["x"], cwd=str(self.root / "private")), ([], 1))
        self.assertEqual(mcp_guard.partition_paths(["x"], cwd=str(self.root / "open")), (["x"], 0))
        self.assertEqual(mcp_guard.filter_paths(["x"], cwd=str(self.root / "private")), [])
        self.assertEqual(mcp_guard.filter_paths(["x"], cwd=str(self.root / "open")), ["x"])


class SegmentTests(PolicyCase):
    def test_segments_depend_on_whether_secrets_guard_is_loaded(self):
        path = str(self.root / "a" / ".ssh" / "key")
        with guard_state(fake_guard()):
            self.assertIs(mcp_guard.is_protected(path), False)
            self.assertIs(mcp_guard.is_protected(str(self.root / ".gnupg" / "x")), True)
        with guard_state(None, "test"):
            for segment in (".ssh", ".sekrety", ".gnupg"):
                self.assertIs(mcp_guard.is_protected(str(self.root / segment / "x")), True, segment)
            self.assertIs(mcp_guard.is_protected(str(self.root / "plain" / "x")), False)

    def test_exclusion_globs_follow_the_loaded_state_and_stay_inside_the_root(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = ":".join([str(self.root / "inside"), str(self.root.parent / "outside"), str(self.root)])
        with guard_state(fake_guard()):
            self.assertEqual(mcp_guard.exclusion_globs(str(self.root)), ["!**/.gnupg/**", "!**/inside/**"])
        with guard_state(None, "test"):
            self.assertEqual(mcp_guard.exclusion_globs(str(self.root)),
                             ["!**/.sekrety/**", "!**/.ssh/**", "!**/.gnupg/**", "!**/inside/**"])


class ProtectedEntriesTests(PolicyCase):
    def test_entries_are_split_on_colons_and_ignore_blanks(self):
        self.assertEqual(mcp_guard.protected_entries(), [])
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = "a:b: :c d"
        self.assertEqual(mcp_guard.protected_entries(), ["a", "b", "c d"])

    def test_relative_entry_is_joined_with_the_working_directory(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = "rel/dir"
        roots = mcp_guard._protected_roots()
        self.assertIn(os.path.join(os.getcwd(), "rel", "dir"), roots)
        self.assertIs(mcp_guard.is_protected(os.path.join(os.getcwd(), "rel", "dir", "x")), True)
        self.assertIs(mcp_guard.is_protected("/elsewhere/rel/dir/x"), False)

    def test_home_and_dotdot_in_entries_are_normalised(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = "~/protected-tree:/srv/a/../b"
        with mock.patch.dict(os.environ, {"HOME": str(self.root)}):
            roots = mcp_guard._protected_roots()
        self.assertIn(str(self.root / "protected-tree"), roots)
        self.assertIn("/srv/b", roots)

    def test_is_under_respects_segment_boundaries(self):
        under = mcp_guard._is_under
        self.assertTrue(under("/a/b", "/"))
        self.assertTrue(under("/a/b", "/a/"))
        self.assertTrue(under("/a", "/a"))
        self.assertTrue(under("/a/b/c", "/a/b"))
        self.assertFalse(under("/ab", "/a"))
        self.assertFalse(under("/b/a", "/a"))


class MessageTests(unittest.TestCase):
    def test_policy_denied_message_and_code(self):
        self.assertEqual(str(mcp_guard.PolicyDenied()), "Ścieżka chroniona: dostęp odrzucony przez politykę.")
        self.assertEqual(mcp_guard.PolicyDenied("x").args, ("x",))
        self.assertEqual(mcp_guard.PolicyDenied.code, "protected_path")

    def test_canonical_rejects_empty_paths_and_zero_bytes(self):
        for value in ("", "  ", "a\x00b", None):
            with self.subTest(value=value), self.assertRaises(mcp_guard.PolicyDenied) as caught:
                mcp_guard.canonical(value)  # type: ignore[arg-type]
            self.assertEqual(str(caught.exception), "Ścieżka jest pusta albo zawiera znak zerowy.")

    def test_canonical_returns_lexical_and_resolved_forms(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = os.path.realpath(tmp)
            os.symlink(real, os.path.join(real, "link"))
            lexical, resolved = mcp_guard.canonical("link/../link/file", real)
            self.assertEqual((lexical, resolved), (os.path.join(real, "link", "file"), os.path.join(real, "file")))
            self.assertEqual(mcp_guard.canonical("sub//x", "/base")[0], "/base/sub/x")


class AuditTests(PolicyCase):
    def test_audit_file_defaults_and_explicit_value(self):
        self.assertEqual(mcp_guard.audit_file(), str(self.audit))
        del os.environ["DANACO_CODE_MCP_CORE_AUDIT_FILE"]
        self.assertEqual(mcp_guard.audit_file(), str(self.root / "danaco-tools" / "audit.jsonl"))

    def test_event_has_time_session_and_unescaped_text_and_private_files(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "sess-audit"}):
            mcp_guard.audit({"event": "probe", "text": "zażółć"})
        raw = self.audit.read_text(encoding="utf-8")
        self.assertIn("zażółć", raw)
        record = json.loads(raw)
        self.assertRegex(record["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual((record["session"], record["event"]), ("sess-audit", "probe"))
        self.assertEqual(self.audit.stat().st_mode & 0o777, 0o600)

    def test_audit_directory_is_private_and_failures_are_silent(self):
        del os.environ["DANACO_CODE_MCP_CORE_AUDIT_FILE"]
        mcp_guard.audit({"event": "probe"})
        self.assertEqual((self.root / "danaco-tools").stat().st_mode & 0o777, 0o700)
        mcp_guard.audit({"event": "probe", "value": object()})  # Nie rzuca.

    def test_invalid_path_is_logged_with_exact_keys(self):
        with self.assertRaises(mcp_guard.PolicyDenied):
            mcp_guard.check_path("read", "", tool="danaco_read")
        event = [e for e in self.events() if e.get("event") == "path"][-1]
        self.assertEqual({key: value for key, value in event.items() if key not in ("ts", "session")},
                         {"event": "path", "tool": "danaco_read", "op": "read", "decision": "deny", "reason": "invalid"})

    def test_decision_is_logged_with_hash_and_default_tool(self):
        target = str(self.root / "file.txt")
        mcp_guard.check_path("read", target)
        event = [e for e in self.events() if e.get("event") == "path"][-1]
        self.assertEqual((event["tool"], event["op"], event["decision"]), ("", "read", "allow"))
        self.assertRegex(event["path_hash"], r"^[0-9a-f]{12}$")
        self.assertNotIn("file.txt", self.audit.read_text(encoding="utf-8"))

    def test_path_with_bytes_outside_utf8_does_not_break_the_decision(self):
        self.assertEqual(mcp_guard.check_path("read", str(self.root / "bad\udcff.txt")), str(self.root / "bad\udcff.txt"))

    def test_guard_source_is_announced_once_with_its_fields(self):
        with guard_state(None, "przyczyna testowa"):
            mcp_guard.check_path("read", str(self.root / "a"))
            mcp_guard.check_path("read", str(self.root / "b"))
        announced = [e for e in self.events() if e.get("event") == "guard_source"]
        self.assertEqual(len(announced), 1)
        self.assertEqual((announced[0]["source"], announced[0]["file"], announced[0]["reason"]), ("fallback", "", "przyczyna testowa"))


class StatusAndLoadingTests(PolicyCase):
    def test_status_reports_loaded_guard_and_fallback_with_reason(self):
        os.environ["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = "/x:/y"
        with guard_state(fake_guard()):
            info = mcp_guard.status()
        self.assertEqual((info["source"], info["file"], info["reason"], info["protected_env"]), ("secrets_guard", "/fake/secrets_guard.py", "", ["/x", "/y"]))
        with guard_state(None, "powód zapasowy"):
            info = mcp_guard.status()
        self.assertEqual((info["source"], info["reason"]), ("fallback", "powód zapasowy"))

    def test_guard_directories_keep_order_and_skip_missing_files_and_duplicates(self):
        first, second, empty = self.root / "first", self.root / "second", self.root / "empty"
        for directory in (first, second):
            directory.mkdir()
            (directory / "secrets_guard.py").write_text("DIRECTORY = {}\n", encoding="utf-8")
        empty.mkdir()
        os.environ["DANACO_CODE_MCP_CORE_GUARDS_DIR"] = str(first)
        directories = mcp_guard._guard_directories()
        self.assertEqual(directories[0], str(first))
        self.assertEqual(len(directories), len(set(directories)))
        os.environ["DANACO_CODE_MCP_CORE_GUARDS_DIR"] = str(empty)
        self.assertNotIn(str(empty), mcp_guard._guard_directories())
        os.environ["DANACO_CODE_MCP_CORE_GUARDS_DIR"] = ""
        self.assertNotIn("", mcp_guard._guard_directories())

    def load_with(self, directories: list[str]) -> types.ModuleType | None:
        saved_modules = sys.modules.pop("secrets_guard", None)
        saved_state, saved_path = dict(mcp_guard._STATE), list(sys.path)
        mcp_guard._STATE.update({"loaded": False, "module": None, "source": "", "reason": ""})
        try:
            with mock.patch.object(mcp_guard, "_guard_directories", return_value=directories):
                module = mcp_guard._load_secrets_guard()
            self.assertEqual(sys.path, saved_path)
            return module
        finally:
            sys.modules.pop("secrets_guard", None)
            if saved_modules is not None:
                sys.modules["secrets_guard"] = saved_modules
            self.loaded_state = dict(mcp_guard._STATE)
            mcp_guard._STATE.clear()
            mcp_guard._STATE.update(saved_state)

    def test_missing_directories_give_the_fallback_reason(self):
        self.assertIsNone(self.load_with([]))
        self.assertEqual((self.loaded_state["loaded"], self.loaded_state["reason"]), (True, MISSING_MESSAGE))

    def test_broken_module_gives_the_fallback_reason_and_restores_the_search_path(self):
        broken = self.root / "broken"
        broken.mkdir()
        (broken / "secrets_guard.py").write_text("raise ImportError('brak hook_messages')\n", encoding="utf-8")
        self.assertIsNone(self.load_with([str(broken)]))
        self.assertRegex(self.loaded_state["reason"], r"^import secrets_guard nieudany: ImportError: brak hook_messages$")

    def test_working_module_is_loaded_from_the_first_directory_and_remembered(self):
        first, second = self.root / "one", self.root / "two"
        for directory, marker in ((first, "pierwszy"), (second, "drugi")):
            directory.mkdir()
            (directory / "secrets_guard.py").write_text(f"MARKER = {marker!r}\nDIRECTORY = {{}}\n", encoding="utf-8")
        module = self.load_with([str(first), str(second)])
        self.assertEqual(getattr(module, "MARKER", ""), "pierwszy")
        self.assertEqual(self.loaded_state["source"], str(first / "secrets_guard.py"))
        self.assertEqual(self.loaded_state["reason"], "")

    def test_second_call_does_not_import_again(self):
        sentinel = fake_guard()
        with guard_state(sentinel), mock.patch.object(mcp_guard.importlib, "import_module", side_effect=AssertionError("ponowny import")):
            self.assertIs(mcp_guard._load_secrets_guard(), sentinel)


class MaskThresholdTests(unittest.TestCase):
    def test_value_of_eight_characters_is_masked_and_seven_is_not(self):
        self.assertEqual(mcp_guard.mask("API_TOKEN=12345678"), f"API_TOKEN={mcp_guard.MASK}")
        self.assertEqual(mcp_guard.mask("API_TOKEN=1234567"), "API_TOKEN=1234567")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
