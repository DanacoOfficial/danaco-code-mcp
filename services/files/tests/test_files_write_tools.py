# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_write_tools.py
# Responsibility:   Testy narzędzi zapisu programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzi zapisu programu Files: Write, Edit, NotebookEdit.

Rejestr odczytów (moduł state) jest zastąpiony mockiem `FakeState`, a serwer to rzeczywisty `mcp_core.Server` z przechwyconym
wyjściem, więc testy obejmują schemat, koperty wyników i czysty wynik. Testy z prawdziwym rejestrem odczytów sprawdzają współpracę z modułem state.
"""
from __future__ import annotations

import errno
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock


from danaco_files import write_tools as fw
from danaco_core import mcp_core as core
import contract_support as contract

SESSION = "test-session"
SHA8 = r"[0-9a-f]{8}"
# Narzędzie Edit dopisuje ten nagłówek producenta do zmienianych plików .py.
HEADER = "".join(line + "\n" for line in fw.header_lines(".py", fw.current_year()))


class FakeState:
    """Klasa udaje rejestr odczytów: ma te same dwie funkcje co moduł state (record_read, get_read)."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], dict] = {}

    def record_read(self, session: str, path: str, sha256: str, mtime: float, size=None, partial: bool = False, ranges=None) -> None:
        self.entries[(session, os.path.realpath(path))] = {"sha256": sha256, "mtime": mtime, "partial": partial, "ranges": ranges}

    def get_read(self, session: str, path: str):
        return self.entries.get((session, os.path.realpath(path)))


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.env = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "CLAUDE_CODE_SESSION_ID": SESSION, "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"),
            "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache"),
            "DANACO_CODE_MCP_FILES_STATE_DIR": str(self.root / "state"), "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full",
            "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"})
        self.env.start()
        keep = ("DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_CORE_CACHE_DIR", "DANACO_CODE_MCP_FILES_STATE_DIR",
                "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL", "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT")
        for name in [n for n in os.environ if n.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_")) and n not in keep]:
            os.environ.pop(name)
        self.state = FakeState()
        self.state_patch = mock.patch.object(fw, "files_state", return_value=self.state)
        self.state_patch.start()
        self.mock_registry_active = True
        self.out: list = []
        self.server = self.make_server(self.out)

    def tearDown(self) -> None:
        if self.mock_registry_active:
            self.state_patch.stop()
        self.env.stop()
        self.tmp.cleanup()

    def use_real_registry(self) -> None:
        self.state_patch.stop()
        self.mock_registry_active = False

    @staticmethod
    def make_server(out: list) -> core.Server:
        tools = {tool.name: tool for tool in fw.build_tools()}
        return core.Server("Danaco", "1.0", lambda: tools, "Instrukcje próbne.", area="FILES", emit=out.append)

    def call(self, name: str, arguments: dict, server=None, out=None) -> dict:
        server, out = server or self.server, self.out if out is None else out
        out.clear()
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, sync=True)
        self.assertEqual(len(out), 1)
        return out[0]["result"]

    def make(self, name: str, content, read: bool = True, mode: int | None = None) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        if mode is not None:
            path.chmod(mode)
        if read:
            self.mark_read(str(path))
        return str(path)

    def mark_read(self, path: str, ranges=None) -> None:
        raw = Path(path).read_bytes()
        self.state.record_read(SESSION, path, fw._sha(raw), os.stat(path).st_mtime, partial=ranges is not None, ranges=ranges)

    @staticmethod
    def text(result: dict) -> str:
        return core.strip_mark(result["content"][0]["text"])

    @staticmethod
    def data(result: dict) -> dict:
        return result["structuredContent"]

    def assert_error(self, result: dict, code: str) -> dict:
        self.assertTrue(result["isError"], self.text(result))
        error = self.data(result)["error"]
        self.assertEqual(error["code"], code, error)
        return error

    def assert_clean(self, result: dict) -> None:
        self.assertEqual(core.lint_text(self.text(result)), [], self.text(result))

    def notebook_file(self, name: str = "n.ipynb", minor: int = 5, read: bool = True) -> str:
        cells: list[dict[str, Any]] = [
            {"cell_type": "markdown", "id": "m1", "metadata": {}, "source": ["# Tytuł\n", "opis"]},
            {"cell_type": "code", "execution_count": 3, "id": "c1", "metadata": {"collapsed": True},
             "outputs": [{"name": "stdout", "output_type": "stream", "text": ["wynik\n"]},
                         {"data": {"image/png": "A" * 4096, "text/plain": ["<Figure>"]}, "metadata": {}, "output_type": "display_data"}],
             "source": ["print('x')\n", "1 + 1"]},
            {"cell_type": "code", "execution_count": None, "id": "c2", "metadata": {}, "outputs": [], "source": ["y = 2"]},
        ]
        if minor < 5:
            for cell in cells:
                cell.pop("id")
        document = {"cells": cells, "metadata": {"kernelspec": {"language": "python", "name": "python3"}, "widgets": {"a": 1}},
                    "nbformat": 4, "nbformat_minor": minor}
        path = self.root / name
        path.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        if read:
            self.mark_read(str(path))
        return str(path)

    def lint_events(self) -> list[dict]:
        audit = self.root / "audit.jsonl"
        lines = audit.read_text(encoding="utf-8").splitlines() if audit.exists() else []
        return [event for event in map(json.loads, lines) if event.get("event") == "lint"]

    def leftovers(self, directory: Path) -> list[str]:
        return [n for n in os.listdir(directory) if n.startswith(".dcc-tmp-")]


class WriteTests(Base):
    def test_create_file_returns_confirmation_without_echo(self):
        path = str(self.root / "a.txt")
        result = self.call("Write", {"file_path": path, "content": "pierwszy\ndrugi\n"})
        self.assertFalse(result["isError"])
        self.assertRegex(self.text(result), rf"^OK {SHA8} 15B \+2-0$")
        self.assertEqual(Path(path).read_text(), "pierwszy\ndrugi\n")
        data = self.data(result)
        self.assertTrue(data["created"])
        self.assertEqual(data["sha256"], fw._sha(b"pierwszy\ndrugi\n"))
        self.assertNotIn("content", data)
        self.assert_clean(result)
        self.assertRegex(self.text(self.call("Write", {"file_path": path, "content": "x", "verbosity": "quiet"})), rf"^OK {SHA8} 1B$")

    def test_create_mode_rejects_existing_file(self):
        path = self.make("a.txt", "stare")
        result = self.call("Write", {"file_path": path, "content": "nowe", "mode": "create"})
        self.assert_error(result, "exists")
        self.assertEqual(Path(path).read_text(), "stare")

    def test_overwrite_requires_read_and_detects_change_since_read(self):
        path = self.make("a.txt", "stare", read=False)
        self.assert_error(self.call("Write", {"file_path": path, "content": "nowe"}), "stale")
        self.mark_read(path)
        Path(path).write_text("zmienione przez kogoś")
        self.assert_error(self.call("Write", {"file_path": path, "content": "nowe"}), "stale")
        self.assertEqual(Path(path).read_text(), "zmienione przez kogoś")
        self.mark_read(path)
        self.assertFalse(self.call("Write", {"file_path": path, "content": "nowe"})["isError"])
        self.assertEqual(Path(path).read_text(), "nowe")
        self.assertEqual(self.state.get_read(SESSION, path)["sha256"], fw._sha(b"nowe"))

    def test_expect_sha256_replaces_read_registry(self):
        path = self.make("a.txt", "stare", read=False)
        wrong = self.call("Write", {"file_path": path, "content": "nowe", "expect_sha256": "0" * 64})
        self.assert_error(wrong, "stale")
        good = self.call("Write", {"file_path": path, "content": "nowe", "expect_sha256": fw._sha(b"stare")[:12]})
        self.assertFalse(good["isError"])

    def test_stale_check_can_be_disabled(self):
        path = self.make("a.txt", "stare", read=False)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_STALE_CHECK": "0"}):
            self.assertFalse(self.call("Write", {"file_path": path, "content": "nowe"})["isError"])

    def test_skip_if_identical_keeps_file_untouched(self):
        path = self.make("a.txt", "to samo\n")
        before = os.stat(path).st_mtime_ns
        result = self.call("Write", {"file_path": path, "content": "to samo\n"})
        self.assertRegex(self.text(result), rf"^OK = {SHA8}$")
        self.assertEqual(os.stat(path).st_mtime_ns, before)
        forced = self.call("Write", {"file_path": path, "content": "to samo\n", "skip_if_identical": False})
        self.assertNotIn("=", self.text(forced))

    def test_append_and_prepend(self):
        path = self.make("a.txt", "środek\n")
        self.call("Write", {"file_path": path, "content": "koniec\n", "mode": "append"})
        self.call("Write", {"file_path": path, "content": "początek\n", "mode": "prepend"})
        self.assertEqual(Path(path).read_text(), "początek\nśrodek\nkoniec\n")
        fresh = str(self.root / "b.txt")
        self.call("Write", {"file_path": fresh, "content": "x", "mode": "append"})
        self.assertEqual(Path(fresh).read_text(), "x")

    def test_byte_order_mark_and_crlf_style_of_existing_file_are_kept(self):
        path = self.make("a.txt", b"\xef\xbb\xbfjeden\r\ndwa\r\n")
        self.call("Write", {"file_path": path, "content": "trzy\ncztery\n"})
        self.assertEqual(Path(path).read_bytes(), b"\xef\xbb\xbftrzy\r\ncztery\r\n")

    def test_eol_conversion(self):
        path = str(self.root / "a.txt")
        self.call("Write", {"file_path": path, "content": "a\nb\n", "eol": "crlf"})
        self.assertEqual(Path(path).read_bytes(), b"a\r\nb\r\n")
        self.mark_read(path)
        self.call("Write", {"file_path": path, "content": "a\r\nb\r\n", "eol": "lf"})
        self.assertEqual(Path(path).read_bytes(), b"a\nb\n")

    def test_content_from_copies_file_and_conflicts_are_rejected(self):
        source = self.make("zrodlo.txt", "treść źródłowa\n")
        target = str(self.root / "copy.txt")
        self.assertFalse(self.call("Write", {"file_path": target, "content_from": source})["isError"])
        self.assertEqual(Path(target).read_text(), "treść źródłowa\n")
        self.assertTrue(self.call("Write", {"file_path": target, "content": "x", "content_from": source})["isError"])
        self.assertTrue(self.call("Write", {"file_path": target})["isError"])

    def test_dry_run_shows_diff_and_writes_nothing(self):
        path = self.make("a.txt", "jeden\ndwa\n")
        result = self.call("Write", {"file_path": path, "content": "jeden\ntrzy\n", "dry_run": True})
        text = self.text(result)
        self.assertRegex(text.split("\n")[0], rf"^DRY {SHA8} 11B \+1-1$")
        self.assertIn("--- a/a.txt", text)
        self.assertIn("-dwa", text)
        self.assertIn("+trzy", text)
        self.assertEqual(Path(path).read_text(), "jeden\ndwa\n")
        missing = str(self.root / "created" / "b.txt")
        self.call("Write", {"file_path": missing, "content": "x", "dry_run": True, "mkdir_parents": True})
        self.assertFalse(os.path.exists(os.path.dirname(missing)))

    def test_mkdir_parents_and_mode_octal(self):
        path = str(self.root / "a" / "b" / "c.txt")
        self.assert_error(self.call("Write", {"file_path": path, "content": "x"}), "not_found")
        self.assertFalse(self.call("Write", {"file_path": path, "content": "x", "mkdir_parents": True, "mode_octal": "0640"})["isError"])
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o640)
        self.assertTrue(self.call("Write", {"file_path": path, "content": "x", "mode_octal": "999"})["isError"])

    def test_size_limit(self):
        path = str(self.root / "a.txt")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_MAX_BYTES": "10"}):
            self.assert_error(self.call("Write", {"file_path": path, "content": "x" * 11}), "too_large")
        self.assertFalse(os.path.exists(path))

    def test_validation_warn_and_reject(self):
        path = str(self.root / "a.json")
        warn = self.call("Write", {"file_path": path, "content": "{\"a\": }"})
        self.assertFalse(warn["isError"])
        self.assertRegex(self.text(warn), r"\nwarn: json: wiersz 1, kolumna \d+")
        self.mark_read(path)
        reject = self.call("Write", {"file_path": path, "content": "{\"b\": }", "validate": "reject"})
        self.assert_error(reject, "invalid_argument")
        self.assertEqual(Path(path).read_text(), "{\"a\": }")
        self.assertFalse(self.call("Write", {"file_path": path, "content": "{\"b\": 1}", "validate": "reject"})["isError"])

    def test_base64_encoding_writes_bytes(self):
        path = str(self.root / "a.bin")
        self.call("Write", {"file_path": path, "content": "AAEC/w==", "encoding": "base64"})
        self.assertEqual(Path(path).read_bytes(), b"\x00\x01\x02\xff")
        self.assertTrue(self.call("Write", {"file_path": path, "content": "nie base64!", "encoding": "base64", "mode": "append"})["isError"])

    def test_roots_allowed_restrict_destination(self):
        allowed = self.root / "allowed_dir"
        allowed.mkdir()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_ROOTS_ALLOWED": str(allowed)}):
            self.assertFalse(self.call("Write", {"file_path": str(allowed / "a.txt"), "content": "x"})["isError"])
            outside = str(self.root / "outside.txt")
            self.assert_error(self.call("Write", {"file_path": outside, "content": "x"}), "protected_path")
            self.assertFalse(os.path.exists(outside))

    def test_backup_of_overwritten_file(self):
        path = self.make("a.txt", "stara treść")
        backups = self.root / "backups"
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(backups)}):
            self.call("Write", {"file_path": path, "content": "nowa", "backup": True})
        copies = list(backups.iterdir())
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(), "stara treść")

    def test_requested_backup_that_cannot_be_created_aborts_write(self):
        path = self.make("a.txt", "stara")
        blocker = self.root / "blocker"
        blocker.write_text("plik zamiast katalogu")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(blocker / "backups")}):
            result = self.call("Write", {"file_path": path, "content": "nowa", "backup": True})
        self.assert_error(result, "invalid_argument")
        self.assertEqual(Path(path).read_text(), "stara")

    def test_backup_policy_is_the_same_for_every_tool(self):
        path = self.make("a.txt", "stara")
        notebook = self.notebook_file()
        backups = self.root / "backups"
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(backups)}):
            self.call("Edit", {"file_path": path, "old_string": "stara", "new_string": "nowa"})
            self.assertFalse(backups.exists())
            self.call("Edit", {"file_path": path, "old_string": "nowa", "new_string": "trzecia", "backup": True})
            self.call("NotebookEdit", {"file_path": notebook, "action": "delete", "cell_id": "c2", "backup": True})
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(backups), "DANACO_CODE_MCP_FILES_BACKUP": "1"}):
            self.mark_read(path)
            self.call("Write", {"file_path": path, "content": "czwarta"})
        names = sorted(item.name.split(".")[0] for item in backups.iterdir())
        self.assertEqual(names, ["a", "a", "n"])

    def test_final_newline_option(self):
        path = str(self.root / "a.txt")
        self.call("Write", {"file_path": path, "content": "x", "final_newline": "add"})
        self.assertEqual(Path(path).read_text(), "x\n")

    def test_cp1250_roundtrip_keeps_encoding_of_existing_file(self):
        path = self.make("a.txt", "zażółć\n".encode("cp1250"))
        self.call("Write", {"file_path": path, "content": "gęślą\n"})
        self.assertEqual(Path(path).read_bytes(), "gęślą\n".encode("cp1250"))


class EditTests(Base):
    def edit(self, path: str, **fields) -> dict:
        return self.call("Edit", {"file_path": path, **fields})

    def test_single_replacement_matches_builtin_fields(self):
        path = self.make("a.py", "x = 1\ny = 2\n")
        result = self.edit(path, old_string="y = 2", new_string="y = 3")
        self.assertRegex(self.text(result), rf"^OK 1x {SHA8} \+1-1 undo={SHA8}$")
        self.assertEqual(Path(path).read_text(), HEADER + "x = 1\ny = 3\n")
        self.assert_clean(result)
        self.assertEqual(self.state.get_read(SESSION, path)["sha256"], fw._sha(Path(path).read_bytes()))
        self.assertNotIn("old_string", self.data(result))

    def test_edit_requires_read_in_session(self):
        path = self.make("a.txt", "abc", read=False)
        error = self.assert_error(self.edit(path, old_string="b", new_string="x"), "stale")
        self.assertIn("odczyt", error["message"])
        self.assertEqual(Path(path).read_text(), "abc")

    def test_ambiguous_match_lists_lines_and_changes_nothing(self):
        path = self.make("a.txt", "foo\nbar\nfoo\n")
        error = self.assert_error(self.edit(path, old_string="foo", new_string="baz"), "ambiguous")
        self.assertIn("1, 3", error["message"])
        self.assertEqual(Path(path).read_text(), "foo\nbar\nfoo\n")

    def test_replace_all_occurrence_and_expected_count(self):
        path = self.make("a.txt", "foo\nbar\nfoo\nfoo\n")
        self.assertEqual(self.data(self.edit(path, old_string="foo", new_string="X", replace_all=True))["replacements"], 3)
        self.assertEqual(Path(path).read_text(), "X\nbar\nX\nX\n")
        self.edit(path, old_string="X", new_string="Y", occurrence=2)
        self.assertEqual(Path(path).read_text(), "X\nbar\nY\nX\n")
        self.assert_error(self.edit(path, old_string="X", new_string="Z", expected_count=3), "ambiguous")
        self.assertEqual(Path(path).read_text(), "X\nbar\nY\nX\n")
        self.assertFalse(self.edit(path, old_string="X", new_string="Z", expected_count=2)["isError"])
        self.assertEqual(Path(path).read_text(), "Z\nbar\nY\nZ\n")
        self.assert_error(self.edit(path, old_string="Z", new_string="Q", occurrence=5), "no_match")
        self.assertTrue(self.edit(path, old_string="Z", new_string="Q", occurrence=1, replace_all=True)["isError"])

    def test_regex_with_groups(self):
        path = self.make("a.txt", "v1.2.3\nv4.5.6\n")
        self.edit(path, old_string=r"v(\d+)\.(\d+)\.\d+", new_string=r"\2/\1", regex=True, replace_all=True)
        self.assertEqual(Path(path).read_text(), "2/1\n5/4\n")
        self.assert_error(self.edit(path, old_string="(", new_string="x", regex=True), "invalid_argument")

    def test_no_match_diagnostics_tabs_vs_spaces(self):
        path = self.make("a.py", "def f():\n\tif x:\n\t\treturn 1\n")
        error = self.assert_error(self.edit(path, old_string="    if x:\n        return 1", new_string="pass"), "no_match")
        self.assertIn("białych znakach", error["message"])
        self.assertIn("tabulator", error["message"])
        self.assertIn("whitespace=", error["hint"])
        self.assertLessEqual(len(error["message"]), 400)

    def test_no_match_reports_closest_fragment(self):
        path = self.make("a.py", "alpha = 1\nbeta_value = compute(2)\ngamma = 3\n")
        error = self.assert_error(self.edit(path, old_string="beta_value = compute(3)", new_string="x"), "no_match")
        self.assertRegex(error["message"], r"Najbliższy fragment: wiersze 2–2 \(\d+%\)")
        self.assertIn("line_range=[2,2]", error["hint"])

    def test_no_match_reports_case_difference(self):
        path = self.make("a.txt", "Hello World\n")
        self.assertIn("wielkością liter", self.assert_error(self.edit(path, old_string="hello world", new_string="x"), "no_match")["message"])

    def test_whitespace_tolerance_modes(self):
        path = self.make("a.py", "def f():\n\tif x:\n\t\treturn 1\n")
        old = "    if x:\n        return 1"
        self.assertFalse(self.edit(path, old_string=old, new_string="    if y:\n        return 2", whitespace="indent")["isError"])
        self.assertEqual(Path(path).read_text(), HEADER + "def f():\n\tif y:\n\t\treturn 2\n")
        spaced = self.make("b.txt", "alfa   beta\ngamma\n")
        self.assertFalse(self.edit(spaced, old_string="alfa beta gamma", new_string="X", whitespace="normalize")["isError"])
        self.assertEqual(Path(spaced).read_text(), "X\n")
        trailing = self.make("c.txt", "linia  \nnastępna\n")
        self.assertFalse(self.edit(trailing, old_string="linia\nnastępna", new_string="A\nB", whitespace="trailing")["isError"])
        self.assertEqual(Path(trailing).read_text(), "A\nB\n")

    def test_dry_run_returns_diff_and_does_not_write(self):
        path = self.make("a.txt", "jeden\ndwa\n")
        before = (Path(path).read_bytes(), os.stat(path).st_mtime_ns)
        result = self.edit(path, old_string="dwa", new_string="trzy", dry_run=True)
        text = self.text(result)
        self.assertRegex(text.split("\n")[0], rf"^DRY 1x {SHA8} \+1-1$")
        self.assertIn("-dwa", text)
        self.assertIn("+trzy", text)
        self.assertEqual((Path(path).read_bytes(), os.stat(path).st_mtime_ns), before)
        self.assertEqual(self.data(result)["undo_id"], "")

    def test_context_lines_and_unified_diff(self):
        path = self.make("a.txt", "1\n2\n3\n4\n5\n6\n7\n")
        text = self.text(self.edit(path, old_string="4", new_string="X", context_lines=1, diff="unified"))
        self.assertIn("@@", text)
        self.assertIn("3\t3\n4\tX\n5\t5", text)

    def test_markdown_file_edit_result_passes_linter(self):
        path = self.make("a.md", "# Tytuł\n\n## Sekcja\n\n---\ntreść\n")
        result = self.edit(path, old_string="treść", new_string="nowa treść", diff="unified", context_lines=2)
        text = self.text(result)
        self.assertIn("-treść", text)
        self.assertIn("## Sekcja", text)
        self.assertEqual(self.lint_events(), [])
        self.mark_read(path)
        self.call("Write", {"file_path": path, "content": "# Nowy\n\n---\n", "diff": "unified"})
        self.assertEqual(self.lint_events(), [])

    def test_expect_sha256(self):
        path = self.make("a.txt", "abc", read=False)
        self.assert_error(self.edit(path, old_string="b", new_string="x", expect_sha256="f" * 64), "stale")
        self.assertFalse(self.edit(path, old_string="b", new_string="x", expect_sha256=fw._sha(b"abc"))["isError"])
        self.assertEqual(Path(path).read_text(), "axc")

    def test_change_after_read_is_rejected(self):
        path = self.make("a.txt", "abc")
        Path(path).write_text("abcd")
        self.assert_error(self.edit(path, old_string="a", new_string="x"), "stale")
        self.assertEqual(Path(path).read_text(), "abcd")

    def test_transaction_applies_all_changes(self):
        path = self.make("a.txt", "a\nb\nc\n")
        result = self.edit(path, edits=[{"old_string": "a", "new_string": "A"}, {"old_string": "c", "new_string": "C"},
                                        {"old_string": "A", "new_string": "AA"}])
        self.assertEqual(Path(path).read_text(), "AA\nb\nC\n")
        self.assertEqual(self.data(result)["replacements"], 3)

    def test_transaction_failure_leaves_file_and_reports_failing_change(self):
        path = self.make("a.txt", "a\nb\nc\n")
        sha_before, mtime_before = fw._sha(Path(path).read_bytes()), os.stat(path).st_mtime_ns
        result = self.edit(path, edits=[{"old_string": "a", "new_string": "A"}, {"old_string": "nie ma", "new_string": "x"},
                                        {"old_string": "c", "new_string": "C"}])
        error = self.assert_error(result, "no_match")
        self.assertRegex(error["message"], r"Zero zmian zapisano; nie pasuje zmiana 2 z 3")
        self.assertEqual(fw._sha(Path(path).read_bytes()), sha_before)
        self.assertEqual(os.stat(path).st_mtime_ns, mtime_before)
        self.assertEqual(self.leftovers(self.root), [])

    def test_transaction_reports_every_failing_change(self):
        path = self.make("a.txt", "a\nb\n")
        error = self.assert_error(self.edit(path, edits=[{"old_string": "x", "new_string": "1"}, {"old_string": "a", "new_string": "A"},
                                                         {"old_string": "y", "new_string": "2"}]), "no_match")
        self.assertIn("zmiana 1, 3 z 3", error["message"])

    def test_transaction_independent_mode(self):
        path = self.make("a.txt", "a\nb\n")
        self.edit(path, edits=[{"old_string": "a", "new_string": "b"}, {"old_string": "b", "new_string": "c"}], apply="independent")
        self.assertEqual(Path(path).read_text(), "b\nc\n")
        overlap = self.edit(path, edits=[{"old_string": "b\nc", "new_string": "1"}, {"old_string": "c", "new_string": "2"}], apply="independent")
        self.assert_error(overlap, "invalid_argument")
        self.assertEqual(Path(path).read_text(), "b\nc\n")

    def test_on_missing_skip(self):
        path = self.make("a.txt", "a\n")
        result = self.edit(path, edits=[{"old_string": "a", "new_string": "A"}, {"old_string": "nie ma", "new_string": "x", "on_missing": "skip"}])
        self.assertFalse(result["isError"])
        self.assertEqual(self.data(result)["skipped"], [2])
        self.assertEqual(Path(path).read_text(), "A\n")
        idempotent = self.edit(path, old_string="brak", new_string="x", on_missing="skip")
        self.assertRegex(self.text(idempotent), rf"^OK 0x {SHA8} \+0-0$")

    def test_edits_exclude_single_mode_fields_and_can_be_disabled(self):
        path = self.make("a.txt", "a\n")
        self.assertTrue(self.edit(path, old_string="a", new_string="b", edits=[{"old_string": "a", "new_string": "b"}])["isError"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_EDIT_BATCH": "0"}):
            tools = {tool.name: tool for tool in fw.build_tools()}
            self.assertNotIn("edits", tools["Edit"].definition()["inputSchema"]["properties"])
            self.assertNotIn("edits", tools["Edit"].description)
            out: list = []
            server = self.make_server(out)
            result = self.call("Edit", {"file_path": path, "edits": [{"old_string": "a", "new_string": "b"}]}, server, out)
            self.assertTrue(result["isError"])
        self.assertEqual(Path(path).read_text(), "a\n")

    def test_line_range_replace_and_delete(self):
        path = self.make("a.txt", "1\n2\n3\n4\n")
        self.edit(path, line_range=[2, 3], new_string="X\nY")
        self.assertEqual(Path(path).read_text(), "1\nX\nY\n4\n")
        self.edit(path, line_range=[2, 3], new_string="")
        self.assertEqual(Path(path).read_text(), "1\n4\n")
        self.assert_error(self.edit(path, line_range=[1, 9], new_string="x"), "invalid_argument")

    def test_insert_relative_to_anchor_and_line(self):
        path = self.make("a.py", "import os\n\ndef f():\n    pass\n")
        self.edit(path, insert_after="import os", new_string="import sys")
        self.edit(path, insert_before="def f():", new_string="# komentarz")
        self.edit(path, at_line=1, new_string="# nagłówek")
        self.assertEqual(Path(path).read_text(), "# nagłówek\n" + HEADER + "import os\nimport sys\n\n# komentarz\ndef f():\n    pass\n")
        self.assert_error(self.edit(path, insert_after="nie ma takiego wiersza", new_string="x"), "no_match")
        twice = self.make("b.txt", "x\ny\nx\n")
        self.assert_error(self.edit(twice, insert_after="x", new_string="z"), "ambiguous")
        self.assertFalse(self.edit(twice, insert_after="x", new_string="z", at_line=3)["isError"])
        self.assertEqual(Path(twice).read_text(), "x\ny\nx\nz\n")

    def test_insert_after_last_line_without_newline(self):
        path = self.make("a.txt", "a\nb")
        self.edit(path, insert_after="b", new_string="c")
        self.assertEqual(Path(path).read_text(), "a\nb\nc")

    def test_partial_read_allows_old_string_edit(self):
        path = self.make("a.txt", "1\n2\n3\n4\n", read=False)
        self.mark_read(path, ranges=[[1, 2]])
        self.assertFalse(self.edit(path, old_string="4", new_string="X")["isError"])
        self.assertEqual(Path(path).read_text(), "1\n2\n3\nX\n")

    def test_partial_read_limits_line_based_edits_to_read_ranges(self):
        path = self.make("a.txt", "a\nb\nc\nd\n", read=False)
        self.mark_read(path, ranges=[[1, 2]])
        for fields in ({"line_range": [3, 3], "new_string": "x"}, {"line_range": [2, 3], "new_string": "x"},
                       {"insert_after": "c", "new_string": "x"}, {"insert_before": "d", "new_string": "x"}, {"at_line": 4, "new_string": "x"}):
            with self.subTest(fields=fields):
                self.assert_error(self.edit(path, **fields), "stale")
        self.assertEqual(Path(path).read_text(), "a\nb\nc\nd\n")
        self.assertFalse(self.edit(path, line_range=[1, 2], new_string="x\n")["isError"])
        self.mark_read(path, ranges=[[1, 3]])
        self.assertFalse(self.edit(path, insert_after="c", new_string="y")["isError"])
        self.assertEqual(Path(path).read_text(), "x\nc\ny\nd\n")

    def test_partial_read_without_known_ranges_refuses_line_based_edits(self):
        path = self.make("a.txt", "a\nb\n", read=False)
        self.state.record_read(SESSION, path, fw._sha(Path(path).read_bytes()), 0.0, partial=True)
        self.assert_error(self.edit(path, line_range=[1, 1], new_string="x"), "stale")
        self.assertFalse(self.edit(path, old_string="b", new_string="x")["isError"])

    def test_in_lines_restricts_search(self):
        path = self.make("a.txt", "foo\nbar\nfoo\n")
        self.assertFalse(self.edit(path, old_string="foo", new_string="X", in_lines=[3, 3])["isError"])
        self.assertEqual(Path(path).read_text(), "foo\nbar\nX\n")

    def test_whole_word(self):
        path = self.make("a.txt", "id idx id_\nid\n")
        self.edit(path, old_string="id", new_string="ID", replace_all=True, whole_word=True)
        self.assertEqual(Path(path).read_text(), "ID idx id_\nID\n")

    def test_undo_restores_previous_content(self):
        path = self.make("a.txt", "przed\n")
        undo_id = self.data(self.edit(path, old_string="przed", new_string="po"))["undo_id"]
        self.assertRegex(undo_id, SHA8)
        result = self.edit(path, undo=undo_id)
        self.assertRegex(self.text(result), rf"^OK undo {SHA8}$")
        self.assertEqual(Path(path).read_text(), "przed\n")

    def test_undo_refused_after_external_change_and_for_other_file(self):
        path = self.make("a.txt", "przed\n")
        other = self.make("b.txt", "inny\n")
        undo_id = self.data(self.edit(path, old_string="przed", new_string="po"))["undo_id"]
        self.assert_error(self.edit(other, undo=undo_id), "invalid_argument")
        Path(path).write_text("zmiana z zewnątrz\n")
        self.assert_error(self.edit(path, undo=undo_id), "stale")
        self.assertEqual(Path(path).read_text(), "zmiana z zewnątrz\n")
        self.assert_error(self.edit(path, undo="deadbeef"), "not_found")

    def test_undo_of_file_created_by_edit_removes_it(self):
        path = str(self.root / "created.txt")
        created = self.edit(path, old_string="", new_string="treść\n")
        self.assertEqual(Path(path).read_text(), "treść\n")
        self.edit(path, undo=self.data(created)["undo_id"])
        self.assertFalse(os.path.exists(path))
        self.assert_error(self.edit(path, old_string="a", new_string="b"), "not_found")

    def test_syntax_validation_after_edit(self):
        path = self.make("a.py", "x = 1\n")
        warn = self.edit(path, old_string="x = 1", new_string="x = (")
        self.assertRegex(self.text(warn), r"\nwarn: py: wiersz 1")
        self.mark_read(path)
        reject = self.edit(path, old_string="x = (", new_string="x = ((", validate="reject")
        self.assert_error(reject, "invalid_argument")
        self.assertEqual(Path(path).read_text(), HEADER + "x = (\n")

    def test_validate_toml_and_xml(self):
        toml = self.make("a.toml", "a = 1\n")
        self.assertIn("warn: toml:", self.text(self.edit(toml, old_string="a = 1", new_string="a = ")))
        xml = self.make("a.xml", "<a><b/></a>")
        self.assertIn("warn: xml:", self.text(self.edit(xml, old_string="<b/>", new_string="<b>")))

    def test_crlf_byte_order_mark_and_permissions_are_preserved(self):
        path = self.make("a.txt", b"\xef\xbb\xbfjeden\r\ndwa\r\ntrzy\r\n", mode=0o640)
        self.edit(path, old_string="dwa\ntrzy", new_string="2\n3\n4")
        self.assertEqual(Path(path).read_bytes(), b"\xef\xbb\xbfjeden\r\n2\r\n3\r\n4\r\n")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o640)

    def test_symlink_target_is_edited_and_link_kept(self):
        real = self.make("real.txt", "abc")
        link = self.root / "link.txt"
        link.symlink_to(real)
        self.assertFalse(self.edit(str(link), old_string="b", new_string="X")["isError"])
        self.assertTrue(link.is_symlink())
        self.assertEqual(Path(real).read_text(), "aXc")

    def test_unencodable_text_is_invalid_argument(self):
        path = self.make("a.txt", "zażółć\n".encode("cp1250"))
        error = self.assert_error(self.edit(path, old_string="zażółć", new_string="→"), "invalid_argument")
        self.assertIn("cp1250", error["message"])
        self.assertEqual(Path(path).read_bytes(), "zażółć\n".encode("cp1250"))

    def test_empty_anchor_is_argument_error_also_after_partial_read(self):
        path = self.make("a.txt", "a\nb\n", read=False)
        self.mark_read(path, ranges=[[1, 1]])
        for field in ("insert_after", "insert_before"):
            result = self.edit(path, new_string="x", **{field: ""})
            self.assert_error(result, "invalid_argument")

    def test_unreadable_file_is_not_reported_as_missing(self):
        path = self.make("a.txt", "abc", read=False, mode=0o000)
        try:
            error = self.assert_error(self.edit(path, old_string="a", new_string="b"), "permission")
        finally:
            os.chmod(path, 0o600)
        self.assertIn("prawa odczytu", error["message"])

    def test_binary_file_is_refused(self):
        path = self.make("a.bin", b"\x00\x01\x02binary")
        self.assert_error(self.edit(path, old_string="binary", new_string="x"), "binary")

    def test_missing_file_and_directory(self):
        self.assert_error(self.edit(str(self.root / "missing.txt"), old_string="a", new_string="b"), "not_found")
        self.assert_error(self.edit(str(self.root), old_string="a", new_string="b"), "invalid_argument")

    def test_argument_validation(self):
        path = self.make("a.txt", "a\n")
        for fields in ({"new_string": "x"}, {"old_string": "a"}, {"old_string": "a", "new_string": "a"},
                       {"old_string": "a", "new_string": "b", "line_range": [1, 1]}, {"line_range": [2, 1], "new_string": "x"},
                       {"insert_after": "a", "insert_before": "a", "new_string": "x"}, {"old_string": "a", "new_string": "b", "regex": True,
                                                                                        "whitespace": "normalize"}):
            with self.subTest(fields=fields):
                self.assertTrue(self.edit(path, **fields)["isError"])
        self.assertEqual(Path(path).read_text(), "a\n")

    def test_save_to_stores_patch(self):
        path = self.make("a.txt", "jeden\n")
        result = self.edit(path, old_string="jeden", new_string="dwa", save_to="zmiana.patch")
        saved = Path(self.data(result)["saved_to"])
        self.assertIn("-jeden", saved.read_text())
        self.assertIn("+dwa", saved.read_text())

    def test_parallel_edits_of_one_file_do_not_lose_updates(self):
        path = self.make("a.txt", "".join(f"linia {n}\n" for n in range(8)))
        errors: list = []

        def worker(number: int) -> None:
            out: list = []
            server = self.make_server(out)
            result = self.call("Edit", {"file_path": path, "old_string": f"linia {number}", "new_string": f"zmiana {number}"}, server, out)
            if result["isError"]:
                errors.append(result)

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(Path(path).read_text(), "".join(f"zmiana {n}\n" for n in range(8)))


class AtomicityTests(Base):
    def test_failure_between_write_and_replace_keeps_original_and_leaves_no_temporary_file(self):
        path = self.make("a.txt", "oryginał")
        with mock.patch.object(fw.os, "replace", side_effect=OSError("przerwane")):
            result = self.call("Edit", {"file_path": path, "old_string": "oryginał", "new_string": "nowy"})
        self.assertTrue(result["isError"])
        self.assertEqual(Path(path).read_text(), "oryginał")
        self.assertEqual(self.leftovers(self.root), [])
        with mock.patch.object(fw.os, "link", side_effect=OSError(errno.EIO, "przerwane")):
            self.assertTrue(self.call("Write", {"file_path": str(self.root / "created.txt"), "content": "x"})["isError"])
        self.assertFalse((self.root / "created.txt").exists())
        self.assertEqual(self.leftovers(self.root), [])

    def test_file_changed_between_read_and_replace_is_detected(self):
        path = self.make("a.txt", "abc")

        def intervene(*args, **kwargs):
            Path(path).write_text("cudza zmiana")
            return "abcd1234"

        with mock.patch.object(fw, "undo_save", side_effect=intervene):
            result = self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
        self.assertEqual(result["structuredContent"]["error"]["code"], "stale")
        self.assertEqual(Path(path).read_text(), "cudza zmiana")
        self.assertEqual(self.leftovers(self.root), [])

    def test_in_place_fallback_detects_external_change(self):
        path = self.make("a.txt", "abc")

        def intervene(*args, **kwargs):
            Path(path).write_text("cudza zmiana")
            return "abcd1234"

        with mock.patch.object(fw.tempfile, "mkstemp", side_effect=PermissionError("brak prawa")), \
                mock.patch.object(fw, "undo_save", side_effect=intervene):
            result = self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
        self.assert_error(result, "stale")
        self.assertEqual(Path(path).read_text(), "cudza zmiana")

    def test_in_place_write_failure_keeps_original_content(self):
        path = self.make("a.txt", "oryginał")
        with mock.patch.object(fw.tempfile, "mkstemp", side_effect=PermissionError("brak prawa")), \
                mock.patch.object(fw.os, "pwrite", side_effect=OSError(errno.ENOSPC, "brak miejsca")):
            result = self.call("Edit", {"file_path": path, "old_string": "oryginał", "new_string": "nowy"})
        self.assertTrue(result["isError"])
        self.assertEqual(Path(path).read_text(), "oryginał")

    def test_in_place_write_shorter_content_truncates_tail(self):
        path = self.make("a.txt", "abcdefgh")
        with mock.patch.object(fw.tempfile, "mkstemp", side_effect=PermissionError("brak prawa")):
            self.call("Edit", {"file_path": path, "old_string": "abcdefgh", "new_string": "xy"})
        self.assertEqual(Path(path).read_text(), "xy")

    def test_new_file_created_in_parallel_is_not_overwritten(self):
        real_link = os.link

        def racing_link(source, target, *args, **kwargs):
            Path(target).write_text("utworzony równolegle")
            return real_link(source, target, *args, **kwargs)

        target = self.root / "created.txt"
        for fields in ({"content": "moja treść"}, {"content": "moja treść", "mode": "create"}):
            target.unlink(missing_ok=True)
            with mock.patch.object(fw.os, "link", side_effect=racing_link):
                result = self.call("Write", {"file_path": str(target), **fields})
            self.assert_error(result, "stale")
            self.assertEqual(target.read_text(), "utworzony równolegle")
            self.assertEqual(self.leftovers(self.root), [])
        target.unlink()
        with mock.patch.object(fw.os, "link", side_effect=racing_link):
            created = self.call("Edit", {"file_path": str(target), "old_string": "", "new_string": "z edycji"})
        self.assert_error(created, "stale")
        self.assertEqual(target.read_text(), "utworzony równolegle")

    def test_new_file_without_hard_link_support_falls_back_to_exclusive_check(self):
        target = self.root / "created.txt"
        with mock.patch.object(fw.os, "link", side_effect=OSError(errno.EPERM, "brak obsługi")):
            self.assertFalse(self.call("Write", {"file_path": str(target), "content": "x"})["isError"])
        self.assertEqual(target.read_text(), "x")

    def test_mode_change_refused_on_foreign_file_leaves_content_untouched(self):
        path = self.make("a.txt", "oryginał")
        with mock.patch.object(fw, "needs_in_place_write", return_value=True), \
                mock.patch.object(fw.os, "fchmod", side_effect=PermissionError(errno.EPERM, "Operation not permitted")):
            result = self.call("Write", {"file_path": path, "content": "nowa", "mode_octal": "0600"})
        error = self.assert_error(result, "permission")
        self.assertNotIn("Errno", error["message"])
        self.assertEqual(Path(path).read_text(), "oryginał")

    def test_permission_errors_have_polish_message_and_code(self):
        path = self.make("a.txt", "oryginał", mode=0o444)
        with mock.patch.object(fw, "needs_in_place_write", return_value=True):
            opening = self.call("Edit", {"file_path": path, "old_string": "oryginał", "new_string": "nowy"})
        with mock.patch.object(fw.tempfile, "mkstemp", side_effect=PermissionError(errno.EACCES, "Permission denied")):
            directory = self.call("Write", {"file_path": str(self.root / "created.txt"), "content": "x"})
        for result in (opening, directory):
            error = self.assert_error(result, "permission")
            self.assertTrue(error["message"].startswith("Brak uprawnień"), error["message"])
            self.assertNotIn("Errno", error["message"])
        self.assertEqual(Path(path).read_text(), "oryginał")
        self.assertFalse((self.root / "created.txt").exists())

    def test_hard_linked_file_is_written_in_place_with_warning(self):
        path = self.make("h.txt", "abc")
        os.link(path, self.root / "h2.txt")
        result = self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
        self.assertIn("warn: zapis nieatomowy", self.text(result))
        self.assertEqual((self.root / "h2.txt").read_text(), "aXc")

    def test_atomic_write_replaces_inode_not_content_in_place(self):
        path = self.make("a.txt", "abc")
        inode = os.stat(path).st_ino
        self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
        self.assertNotEqual(os.stat(path).st_ino, inode)

    def test_non_writable_directory_falls_back_to_in_place_write_with_warning(self):
        path = self.make("a.txt", "abc")
        with mock.patch.object(fw.tempfile, "mkstemp", side_effect=PermissionError("brak prawa")):
            result = self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
        self.assertFalse(result["isError"])
        self.assertIn("warn: zapis nieatomowy", self.text(result))
        self.assertEqual(Path(path).read_text(), "aXc")


class ProtectedPathTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.secret_dir = self.root / ".ssh"
        self.secret_dir.mkdir()

    def test_write_edit_and_notebook_refuse_protected_paths(self):
        existing = self.make(".ssh/id_rsa", "KEY x\n")
        new = str(self.secret_dir / "id_new")
        self.assert_error(self.call("Write", {"file_path": new, "content": "klucz"}), "protected_path")
        self.assertFalse(os.path.exists(new))
        self.assert_error(self.call("Edit", {"file_path": existing, "old_string": "x", "new_string": "y"}), "protected_path")
        self.assertEqual(Path(existing).read_text(), "KEY x\n")
        notebook = str(self.secret_dir / "n.ipynb")
        for action in ("read", "normalize", "export"):
            self.assert_error(self.call("NotebookEdit", {"file_path": notebook, "action": action}), "protected_path")
        self.assert_error(self.call("Write", {"file_path": str(self.root / "a.txt"), "content_from": existing}), "protected_path")

    def test_dotdot_and_symlink_to_protected_directory_are_refused(self):
        target = str(self.secret_dir / "id_new")
        via_dotdot = str(self.root / "x" / ".." / ".ssh" / "id_new")
        self.assert_error(self.call("Write", {"file_path": via_dotdot, "content": "klucz"}), "protected_path")
        link = self.root / "shortcut"
        link.symlink_to(self.secret_dir)
        self.assert_error(self.call("Write", {"file_path": str(link / "id_new"), "content": "klucz"}), "protected_path")
        self.assertFalse(os.path.exists(target))

    def test_protected_paths_from_environment(self):
        blocked = self.root / "protected_dir"
        blocked.mkdir()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(blocked)}):
            self.assert_error(self.call("Write", {"file_path": str(blocked / "a.txt"), "content": "x"}), "protected_path")

    def test_destination_field_is_unknown_to_the_write_tools_and_writes_nothing(self):
        target = str(self.root / "out.txt")
        hidden = str(self.secret_dir / "key")
        for name, arguments in (("Write", {"file_path": target, "content": "x"}),
                                ("Edit", {"file_path": target, "old_string": "", "new_string": "x"}),
                                ("NotebookEdit", {"file_path": target, "action": "read"})):
            with self.subTest(tool=name):
                result = self.call(name, {**arguments, "destination": hidden})
                self.assertTrue(result["isError"])
                self.assertIn("destination", self.text(result))
        self.assertFalse(Path(target).exists())
        self.assertFalse(Path(hidden).exists())

    def test_denial_does_not_reveal_existence(self):
        message = self.assert_error(self.call("Edit", {"file_path": str(self.secret_dir / "missing"), "old_string": "a",
                                                              "new_string": "b"}), "protected_path")["message"]
        self.assertNotIn("nie istnieje", message)


class NotebookTests(Base):
    def run_action(self, path: str, action: str, **fields) -> dict:
        return self.call("NotebookEdit", {"file_path": path, "action": action, **fields})

    def loaded(self, path: str) -> dict:
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def test_read_summarizes_outputs_and_replaces_images_with_marker(self):
        path = self.notebook_file(read=False)
        text = self.text(self.run_action(path, "read"))
        self.assertIn("[0] markdown m1", text)
        self.assertIn("[1] code c1 exec=3", text)
        self.assertIn("  out: stream stdout 1L", text)
        self.assertRegex(text, r"out: display_data \[image/png 3 KB\], text/plain 1L")
        self.assertNotIn("AAAA", text)
        self.assertEqual(self.state.get_read(SESSION, path)["sha256"], fw._sha(Path(path).read_bytes()))

    def test_read_outputs_modes_and_json_format(self):
        path = self.notebook_file()
        self.assertNotIn("out:", self.text(self.run_action(path, "read", outputs="none")))
        full = self.text(self.run_action(path, "read", outputs="full"))
        self.assertIn("[image/png 3 KB]", full)
        self.assertNotIn("AAAA", full)
        shown = self.text(self.run_action(path, "read", outputs="text"))
        self.assertIn("  out> wynik", shown)
        data = self.data(self.run_action(path, "read", format="json"))
        self.assertEqual([item["id"] for item in data["items"]], ["m1", "c1", "c2"])

    def test_outline_find_ranges_and_source_limit(self):
        path = self.notebook_file()
        outline = self.text(self.run_action(path, "read", view="outline"))
        self.assertEqual(outline.split("\n")[1], "[1] code c1 exec=3 print('x') (2L, 2 out)")
        self.assertEqual(self.text(self.run_action(path, "read", find="y = 2", outputs="none")), "[2] code c2\n  y = 2")
        self.assertEqual(self.text(self.run_action(path, "read", find="brak takiego tekstu")), "0")
        self.assertTrue(self.text(self.run_action(path, "read", index_range=[2, 2], outputs="none")).startswith("[2] code c2"))
        self.assertTrue(self.text(self.run_action(path, "read", cell_ids=["m1"])).startswith("[0] markdown m1"))
        limited = self.text(self.run_action(path, "read", source_max_chars=3, index_range=[1, 1], outputs="none"))
        self.assertIn("…[+", limited)

    def test_read_has_no_trailing_spaces_for_empty_source_lines(self):
        path = self.notebook_file()
        self.run_action(path, "replace", cell_id="c2", source="a = 1\n\nb = 2")
        text = self.text(self.run_action(path, "read", cell_ids=["c2"], outputs="none"))
        self.assertEqual(text, "[2] code c2\n  a = 1\n\n  b = 2")
        self.assertEqual([line for line in text.split("\n") if line != line.rstrip()], [])

    def test_notebook_markdown_cells_pass_linter(self):
        path = self.notebook_file()
        self.run_action(path, "read")
        self.run_action(path, "export", export_format="md")
        self.assertEqual(self.lint_events(), [])

    def test_unchanged_since_etag(self):
        path = self.notebook_file()
        etag = self.data(self.run_action(path, "read"))["etag"]
        self.assertEqual(self.text(self.run_action(path, "read", unchanged_since=etag)), f"= {etag}")

    def test_replace_clears_outputs_and_keeps_metadata_and_format(self):
        path = self.notebook_file()
        result = self.run_action(path, "replace", cell_id="c1", source="z = 5")
        self.assertRegex(self.text(result), rf"^OK replace {SHA8}$")
        document = self.loaded(path)
        cell = document["cells"][1]
        self.assertEqual((cell["source"], cell["outputs"], cell["execution_count"], cell["metadata"]), (["z = 5"], [], None, {"collapsed": True}))
        self.assertEqual(Path(path).read_text(), json.dumps(document, indent=1, ensure_ascii=False) + "\n")
        converted = self.run_action(path, "replace", index=1, cell_type="markdown")
        self.assertFalse(converted["isError"])
        self.assertNotIn("outputs", self.loaded(path)["cells"][1])

    def test_cell_insert_delete_move_duplicate(self):
        path = self.notebook_file()
        self.run_action(path, "insert", cell_id="m1", cell_type="markdown", source="nowy opis")
        document = self.loaded(path)
        self.assertEqual([c["cell_type"] for c in document["cells"]], ["markdown", "markdown", "code", "code"])
        new_id = document["cells"][1]["id"]
        self.assertRegex(new_id, r"^[0-9a-f]{8}$")
        self.run_action(path, "insert", index=0, source="# start")
        self.assertEqual(self.loaded(path)["cells"][0]["source"], ["# start"])
        self.run_action(path, "move", cell_id=new_id, new_index=4)
        self.assertEqual(self.loaded(path)["cells"][4]["id"], new_id)
        self.run_action(path, "copy", cell_id="c2")
        ids = [c["id"] for c in self.loaded(path)["cells"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 6)
        self.run_action(path, "delete", cell_id="c2")
        self.assertNotIn("c2", [c["id"] for c in self.loaded(path)["cells"]])

    def test_clear_outputs_and_normalize(self):
        path = self.notebook_file()
        self.run_action(path, "clear_outputs", cell_id="c1")
        cell = self.loaded(path)["cells"][1]
        self.assertEqual((cell["outputs"], cell["execution_count"]), ([], None))
        path2 = self.notebook_file("m.ipynb")
        result = self.run_action(path2, "normalize")
        self.assertEqual(self.data(result)["changed_cells"], [1])
        document = self.loaded(path2)
        self.assertEqual(document["cells"][1]["metadata"], {})
        self.assertNotIn("widgets", document["metadata"])

    def test_export_python_and_markdown(self):
        path = self.notebook_file()
        script = self.text(self.run_action(path, "export"))
        self.assertIn("# %% [markdown] 0\n# # Tytuł\n# opis", script)
        self.assertIn("# %% [code] 1\nprint('x')\n1 + 1", script)
        markdown = self.text(self.run_action(path, "export", export_format="md"))
        self.assertIn("```python\nprint('x')\n1 + 1\n```", markdown)

    def test_ops_are_transactional(self):
        path = self.notebook_file()
        before = Path(path).read_bytes()
        failing = self.run_action(path, "ops", ops=[{"action": "delete", "cell_id": "c2"}, {"action": "replace", "cell_id": "brak", "source": "x"}])
        self.assert_error(failing, "invalid_argument")
        self.assertEqual(Path(path).read_bytes(), before)
        ok = self.run_action(path, "ops", ops=[{"action": "delete", "cell_id": "c2"}, {"action": "replace", "cell_id": "m1", "source": "nowe"},
                                               {"action": "insert", "cell_id": "m1", "source": "po"}])
        self.assertRegex(self.text(ok), rf"^OK 3ops {SHA8}$")
        self.assertEqual([c["source"] for c in self.loaded(path)["cells"]], [["nowe"], ["po"], ["print('x')\n", "1 + 1"]])
        self.assertTrue(self.run_action(path, "ops", ops=[{"action": "export"}])["isError"])

    def test_mutation_requires_read_and_detects_change(self):
        path = self.notebook_file(read=False)
        self.assert_error(self.run_action(path, "delete", cell_id="c2"), "stale")
        self.run_action(path, "read")
        document = self.loaded(path)
        document["metadata"]["zmiana"] = 1
        Path(path).write_text(json.dumps(document, indent=1) + "\n")
        self.assert_error(self.run_action(path, "delete", cell_id="c2"), "stale")
        self.assertFalse(self.run_action(path, "delete", cell_id="c2", expect_sha256=fw._sha(Path(path).read_bytes()))["isError"])

    def test_invalid_notebook_and_invalid_operations_are_refused(self):
        broken = self.make("b.ipynb", json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {},
                                                  "cells": [{"cell_type": "code", "source": "x", "metadata": {}}]}))
        error = self.assert_error(self.run_action(broken, "read"), "invalid_argument")
        self.assertIn("outputs", error["message"])
        self.assert_error(self.run_action(self.make("c.ipynb", "nie json"), "read"), "invalid_argument")
        old = self.make("d.ipynb", json.dumps({"nbformat": 3, "metadata": {}, "worksheets": []}))
        self.assertIn("nbformat 4", self.assert_error(self.run_action(old, "read"), "invalid_argument")["message"])
        path = self.notebook_file()
        for fields in ({"action": "replace", "cell_id": "c1"}, {"action": "delete", "index": 9}, {"action": "move", "cell_id": "c1"},
                       {"action": "insert", "cell_id": "c1", "index": 1}, {"action": "clear_outputs", "cell_id": "m1"},
                       {"action": "replace", "cell_id": "c1", "index": 2, "source": "x"}, {"action": "delete", "cell_id": "złe id!"}):
            with self.subTest(fields=fields):
                self.assertTrue(self.call("NotebookEdit", {"file_path": path, **fields})["isError"])

    def test_byte_order_mark_and_crlf_are_preserved(self):
        path = self.notebook_file()
        raw = Path(path).read_bytes()
        Path(path).write_bytes(b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n"))
        self.mark_read(path)
        self.run_action(path, "delete", cell_id="c2")
        saved = Path(path).read_bytes()
        self.assertTrue(saved.startswith(b"\xef\xbb\xbf{\r\n"))
        self.assertEqual(saved.count(b"\n"), saved.count(b"\r\n"))
        self.assertEqual(len(json.loads(saved.decode("utf-8-sig"))["cells"]), 2)

    def test_notebook_without_cell_ids_keeps_old_format(self):
        path = self.notebook_file(minor=4)
        self.run_action(path, "insert", index=1, source="nowa")
        cells = self.loaded(path)["cells"]
        self.assertTrue(all("id" not in cell for cell in cells))
        self.assertEqual(cells[1]["source"], ["nowa"])

    def notebook_without_ids(self, name: str = "n.ipynb", keep: tuple = ()) -> str:
        path = self.notebook_file(name, read=False)
        document = self.loaded(path)
        for cell in document["cells"]:
            if cell["id"] not in keep:
                cell.pop("id")
        Path(path).write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        self.mark_read(path)
        return path

    def test_insert_assigns_missing_cell_ids_and_keeps_the_rest_byte_for_byte(self):
        path = self.notebook_without_ids()
        original = Path(path).read_bytes()
        result = self.run_action(path, "insert", index=3, source="nowa")
        self.assertFalse(result["isError"], self.text(result))
        self.assertIn("warn: nadano id komórek: 3", self.text(result))
        self.assertEqual(self.data(result)["ids_assigned"], 3)
        document = self.loaded(path)
        identifiers = [cell["id"] for cell in document["cells"]]
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{8}", item) for item in identifiers), identifiers)
        self.assertEqual(len(set(identifiers)), 4)
        self.assertEqual(document["cells"][3]["source"], ["nowa"])
        self.assertEqual(list(document["cells"][1]), ["cell_type", "execution_count", "id", "metadata", "outputs", "source"])
        for cell in document["cells"]:
            cell.pop("id")
        document["cells"].pop(3)
        self.assertEqual((json.dumps(document, indent=1, ensure_ascii=False) + "\n").encode("utf-8"), original)

    def test_normalize_assigns_ids_and_replaces_invalid_or_duplicate_ones(self):
        path = self.notebook_without_ids(keep=("m1",))
        document = self.loaded(path)
        document["cells"][1]["id"] = "zły id!"
        document["cells"][2]["id"] = "m1"
        Path(path).write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
        self.mark_read(path)
        result = self.run_action(path, "normalize")
        self.assertFalse(result["isError"], self.text(result))
        self.assertIn("warn: nadano id komórek: 2", self.text(result))
        identifiers = [cell["id"] for cell in self.loaded(path)["cells"]]
        self.assertEqual(identifiers[0], "m1")
        self.assertEqual(len(set(identifiers)), 3)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{8}", item) for item in identifiers[1:]), identifiers)
        again = self.run_action(path, "normalize")
        self.assertNotIn("warn", self.text(again))

    def test_read_warns_about_missing_ids_without_changing_the_file(self):
        path = self.notebook_without_ids()
        before = Path(path).read_bytes()
        result = self.run_action(path, "read")
        self.assertFalse(result["isError"], self.text(result))
        self.assertIn("warn: komórki bez poprawnego id: 3", self.text(result))
        self.assertEqual(self.data(result)["ids_missing"], 3)
        self.assertEqual(Path(path).read_bytes(), before)

    def test_dry_run_reports_ids_without_writing(self):
        path = self.notebook_without_ids()
        before = Path(path).read_bytes()
        result = self.run_action(path, "delete", index=2, dry_run=True)
        self.assertIn("warn: nadano id komórek: 3 (podgląd, bez zapisu)", self.text(result))
        self.assertEqual(Path(path).read_bytes(), before)

    def test_structural_errors_stay_invalid_argument_without_ids(self):
        no_cells = self.make("e.ipynb", json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {}}))
        self.assertIn("cells", self.assert_error(self.run_action(no_cells, "normalize"), "invalid_argument")["message"])
        wrong = self.make("f.ipynb", json.dumps({"nbformat": 3, "nbformat_minor": 5, "metadata": {}, "cells": []}))
        self.assertIn("nbformat 4", self.assert_error(self.run_action(wrong, "insert", index=0), "invalid_argument")["message"])

    def test_dry_run_and_syntax_check(self):
        path = self.notebook_file()
        before = Path(path).read_bytes()
        result = self.run_action(path, "replace", cell_id="c2", source="def (:\n    %magic\n", dry_run=True, syntax_check=True)
        self.assertRegex(self.text(result), rf"^DRY replace {SHA8}\nwarn: komórka 2: wiersz 1")
        self.assertEqual(self.data(result)["changed_cells"], [2])
        self.assertEqual(Path(path).read_bytes(), before)
        magic = self.run_action(path, "replace", cell_id="c2", source="%matplotlib inline\n!ls\nx = 1\n", syntax_check=True)
        self.assertNotIn("warn", self.text(magic))

    def test_backup_option(self):
        path = self.notebook_file()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP": "1"}):
            self.run_action(path, "delete", cell_id="c2")
        copies = list((self.root / "state" / "backups").iterdir())
        self.assertEqual(len(copies), 1)

    def test_atomic_write_failure_keeps_notebook(self):
        path = self.notebook_file()
        before = Path(path).read_bytes()
        with mock.patch.object(fw.os, "replace", side_effect=OSError("przerwane")):
            self.assertTrue(self.run_action(path, "delete", cell_id="c2")["isError"])
        self.assertEqual(Path(path).read_bytes(), before)
        self.assertEqual(self.leftovers(self.root), [])


class PureLogicTests(unittest.TestCase):
    def ops(self, *pairs, **kwargs):
        return [fw.EditOperation(old=old, new=new, **kwargs) for old, new in pairs]

    def test_compute_edits_sequential_sees_previous_result(self):
        computed = fw.compute_edits("a b", self.ops(("a", "b"), ("b b", "c")), "sequential", True)
        self.assertEqual(computed.text, "c")

    def test_reindent_converts_spaces_to_tabs_and_back(self):
        self.assertEqual(fw.reindent("    a\n        b", "    x\n        y", "\tx\n\t\ty"), "\ta\n\t\tb")
        self.assertEqual(fw.reindent("\ta\n\t\tb", "\tx\n\t\ty", "    x\n        y"), "    a\n        b")
        self.assertEqual(fw.reindent("  a", "  x", "  x"), "  a")

    def test_decode_and_eol_detection(self):
        self.assertEqual(fw.detect_eol("a\r\nb\r\n"), "crlf")
        self.assertEqual(fw.detect_eol("a\nb\r\n"), "mixed")
        self.assertEqual(fw.detect_eol("abc"), "none")
        document = fw.load_doc(b"\xff\xfea\x00\r\x00\n\x00")
        self.assertEqual((document.encoding, document.eol, document.text), ("utf-16-le", "crlf", "a\n"))
        self.assertEqual(document.encode("b\n"), b"\xff\xfeb\x00\r\x00\n\x00")
        with self.assertRaises(core.ToolError):
            fw.load_doc(b"\x00\x01\x02")

    def test_validate_syntax(self):
        self.assertEqual(fw.validate_syntax("a.json", "{}"), "")
        self.assertEqual(fw.validate_syntax("a.unknown", "{"), "")
        self.assertIn("json: wiersz 1", fw.validate_syntax("a.json", "{"))
        self.assertIn("py: wiersz 2", fw.validate_syntax("a.py", "x = 1\ny = (\n"))

    def test_line_statistics(self):
        self.assertEqual(fw.line_stat("a\nb\nc\n", "a\nX\nc\nd\n"), (2, 1))
        self.assertEqual(fw.line_stat("", "a\nb\n"), (2, 0))
        self.assertEqual(fw.line_stat("a\n", "a\n"), (0, 0))

    def test_plural_forms(self):
        self.assertEqual([fw._plural(n, "zamiana", "zamiany", "zamian") for n in (1, 2, 5, 12, 22, 25)],
                         ["1 zamiana", "2 zamiany", "5 zamian", "12 zamian", "22 zamiany", "25 zamian"])


class IntegrationWithFilesState(Base):
    def test_real_registry_roundtrip(self):
        from danaco_files import state as files_state

        self.use_real_registry()
        path = self.make("a.txt", "abc", read=False)
        files_state.record_read(SESSION, path, fw._sha(b"abc"), os.stat(path).st_mtime)
        self.assertFalse(self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})["isError"])
        self.assertEqual(files_state.get_read(SESSION, path)["sha256"], fw._sha(b"aXc"))

    def test_partial_read_by_read_tool_limits_line_based_edits(self):
        from danaco_files import read_tools

        self.use_real_registry()
        tools = {**read_tools.tool_specs(), **fw.tool_specs()}
        out: list = []
        server = core.Server("Danaco", "1.0", lambda: tools, "Instrukcje próbne.", area="FILES", emit=out.append)
        path = self.make("a.txt", "".join(f"linia {n}\n" for n in range(1, 9)), read=False)
        self.assertFalse(self.call("Read", {"file_path": path, "offset": 1, "limit": 3}, server, out)["isError"])
        outside = self.call("Edit", {"file_path": path, "line_range": [5, 5], "new_string": "x\n"}, server, out)
        self.assert_error(outside, "stale")
        self.assertFalse(self.call("Edit", {"file_path": path, "line_range": [2, 3], "new_string": "x\n"}, server, out)["isError"])
        self.assertFalse(self.call("Edit", {"file_path": path, "old_string": "linia 7", "new_string": "siedem"}, server, out)["isError"])

    def test_without_registry_overwrite_needs_expect_sha256(self):
        self.use_real_registry()
        with mock.patch.dict(sys.modules, {"files_state": None}):
            path = self.make("a.txt", "abc", read=False)
            self.assert_error(self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"}), "stale")
            self.assertFalse(self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X",
                                                       "expect_sha256": fw._sha(b"abc")})["isError"])


class SchemaContract(contract.ContractMixin, Base):
    def test_tools_follow_contract_on_every_level_with_and_without_batch(self):
        for level in ("basic", "standard", "full"):
            for batch in ("0", "1"):
                with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": level, "DANACO_CODE_MCP_FILES_EDIT_BATCH": batch}):
                    for tool in fw.build_tools():
                        with self.subTest(level=level, batch=batch, tool=tool.name):
                            self.check_tool("Danaco", tool.definition(), False)

    def test_path_field_is_a_top_level_string_required_in_every_tool(self):
        for tool in fw.build_tools():
            definition = tool.definition()["inputSchema"]
            self.assertEqual(definition["properties"]["file_path"]["type"], "string", tool.name)
            self.assertIn("file_path", definition["required"], tool.name)

    def test_builtin_field_names_are_kept(self):
        tools = {tool.name: tool.definition()["inputSchema"]["properties"] for tool in fw.build_tools()}
        self.assertLessEqual({"file_path", "content"}, set(tools["Write"]))
        self.assertLessEqual({"file_path", "old_string", "new_string", "replace_all"}, set(tools["Edit"]))

    def test_notebook_field_names_differ_from_builtin_by_design(self):
        """Decyzja T-1 pkt 6: pola NotebookEdit to file_path, source, action (wyjątek od D-11)."""
        properties = {tool.name: tool.definition()["inputSchema"] for tool in fw.build_tools()}["NotebookEdit"]
        self.assertLessEqual({"file_path", "action", "source", "cell_id", "cell_type"}, set(properties["properties"]))
        self.assertEqual(properties["required"], ["file_path", "action"])
        self.assertTrue({"notebook_path", "new_source", "edit_mode"}.isdisjoint(properties["properties"]))

    def test_default_level_hides_full_only_fields_and_rejects_them(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "standard"}):
            tools = {tool.name: tool.definition()["inputSchema"]["properties"] for tool in fw.build_tools()}
            self.assertNotIn("encoding", tools["Write"])
            self.assertIn("edits", tools["Edit"])
            self.assertIn("source_max_chars", tools["NotebookEdit"])
            path = self.make("a.txt", "x")
            self.assertTrue(self.call("Write", {"file_path": path, "content": "y", "encoding": "utf-8"})["isError"])

    def test_tool_specs_adapter_matches_loader_interface(self):
        specs = fw.tool_specs()
        self.assertEqual(sorted(specs), ["Edit", "NotebookEdit", "Write"])
        self.assertTrue(all(isinstance(spec, core.ToolSpec) for spec in specs.values()))

    def test_model_receives_only_text_by_default(self):
        path = self.make("a.txt", "abc")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "0"}):
            result = self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})
            failure = self.call("Edit", {"file_path": path, "old_string": "brak", "new_string": "X"})
        self.assertNotIn("structuredContent", result)
        self.assertRegex(self.text(result), rf"^OK 1x {SHA8} \+1-1 undo={SHA8}$")
        self.assertTrue(failure["isError"])
        self.assertTrue(self.text(failure).startswith("ERR no_match: "))

    def test_registry_exposes_three_tools(self):
        self.assertEqual([tool.name for tool in fw.TOOLS], ["Write", "Edit", "NotebookEdit"])
        self.assertTrue(all(tool.kind == "write" for tool in fw.TOOLS))

    def test_results_are_clean_in_every_mode(self):
        path = self.make("a.txt", "jeden\ndwa\n")
        notebook = self.notebook_file("n.ipynb")
        scenarios = [("Write", {"file_path": path, "content": "jeden\ntrzy\n"}, ("text",)),
                     ("Edit", {"file_path": path, "old_string": "trzy", "new_string": "cztery"}, ("text",)),
                     ("Edit", {"file_path": path, "old_string": "nie ma", "new_string": "x"}, ("text",)),
                     ("NotebookEdit", {"file_path": notebook, "action": "read"}, ("text", "compact")),
                     ("NotebookEdit", {"file_path": notebook, "action": "clear_outputs"}, ("text", "compact"))]
        for name, arguments, formats in scenarios:
            output_schema = next(tool for tool in fw.TOOLS if tool.name == name).output_schema()
            for verbosity in ("quiet", "normal"):
                for fmt in formats:
                    with self.subTest(tool=name, verbosity=verbosity, fmt=fmt):
                        args = dict(arguments, verbosity=verbosity)
                        if name == "NotebookEdit":
                            args["format"] = fmt
                        result = self.call(name, args)
                        self.mark_read(path)
                        self.mark_read(notebook)
                        self.assertEqual(core.lint_text(self.text(result), fmt), [], self.text(result))
                        for key in ("content", "old_string", "new_string"):
                            value = arguments.get(key)
                            if isinstance(value, str) and len(value) >= 8:
                                self.assertNotIn(value, self.text(result))
                        self.assertEqual(core.check_against_schema(self.data(result), output_schema), [])


class ConfirmationGrammar(Base):
    def test_confirmations_match_grammar_and_length(self):
        path = self.make("a.txt", "abc")
        rows = [self.text(self.call("Write", {"file_path": str(self.root / "b.txt"), "content": "x"})),
                self.text(self.call("Edit", {"file_path": path, "old_string": "b", "new_string": "X"})),
                self.text(self.call("Write", {"file_path": path, "content": "abc", "dry_run": True, "verbosity": "quiet"}))]
        for row in rows:
            with self.subTest(row=row):
                self.assertRegex(row, r"^(OK|DRY)( \S+)+$")
                self.assertLessEqual(len(row), 80)
                self.assertNotIn("\n", row)

    def test_error_lines_match_grammar(self):
        path = self.make("a.txt", "abc")
        text = self.text(self.call("Edit", {"file_path": path, "old_string": "nie ma", "new_string": "x"}))
        lines = text.split("\n")
        self.assertRegex(lines[0], r"^ERR no_match: ")
        self.assertTrue(len(lines) == 1 or (len(lines) == 2 and lines[1].startswith("hint: ") and len(lines[1]) <= 206))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
