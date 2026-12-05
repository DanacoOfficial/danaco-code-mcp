# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_mcp_core.py
# Responsibility:   Testy mcp_core.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy mcp_core: protokół, argumenty, przelew, ustawienia, ToolSpec (pola wspólne, poziomy schematu, koperta, render,
etag/unchanged, save_to, fields, budżet, błędy zwarte, dziennik aktywności) oraz filtr środowiska zmiennych sterujących."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

MCP = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(MCP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from danaco_core import cache
from danaco_core import mcp_core as core
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from test_activity import ROW_RE

BODY = "wiersz pierwszy\nwiersz drugi"


def marked(text: str, is_error: bool) -> dict:
    """Zwraca oczekiwaną odpowiedź `tools/call` z oznaczeniem KRÓTKIM w pierwszym wierszu i `_meta.danaco`."""
    return {"content": [{"type": "text", "text": core.MARK_SHORT + "\n" + text}], "isError": is_error, "_meta": {"danaco": core.DANACO_META}}


def sample_tools(calls: list | None = None) -> dict:
    """Zwraca zestaw narzędzi próbnych: legacy + trzy ToolSpec (read, write, shell) do ćwiczenia rdzenia."""

    def legacy_echo(arg):
        return f"echo {arg.get('text', '')}"

    def legacy_boom(arg):
        raise RuntimeError("awaria narzędzia")

    def legacy_arg(arg):
        core.text_argument(arg, "text", required=True, low=2)
        return "ok"

    def read(arg, ctx):
        if calls is not None:
            calls.append(("read", dict(arg)))
        mode = arg.get("file_path", "")
        if mode == "missing":
            raise core.ToolError("not_found", "Plik nie istnieje.", 'Sprawdź ścieżkę, np. file_path="/a/b".')
        if mode == "protected":
            raise mcp_guard.PolicyDenied()
        if mode == "boom":
            raise ValueError("wewnętrzny kłopot")
        if mode == "expired":
            raise cache.CursorExpired("Kursor wygasł.")
        if mode == "big":
            return core.ToolResult(data={"lines": 3000}, text="\n".join(f"linia {i} " + "x" * 20 for i in range(3000)))
        return core.ToolResult(data={"lines": 2, "size": 28, "sha256": "ab" * 32}, text=BODY, etag=cache.etag(BODY),
                               digest="", target=mode or "-")

    def write(arg, ctx):
        return core.ToolResult(data={"bytes": 5, "sha8": "1a2b3c4d", "added": 1, "removed": 0},
                               confirm={"quiet": "OK 1a2b3c4d 5B", "compact": "OK 1a2b3c4d 5B +1-0"}, allow_save=False)

    def shell(arg, ctx):
        return core.ToolResult(data={"exitCode": 0, "output_lines": 2, "command": arg.get("command")}, text="a\nb")

    return {
        "danaco_echo": (legacy_echo, "Echo", "Zwraca tekst.\n\n# Instrukcje\n- Test.\n\nNIE należy używać w produkcji.",
                        core.schema({"text": {"type": "string", "description": "Tekst do zwrócenia. Domyślnie pusty."}}),
                        {"readOnlyHint": True}, None),
        "danaco_boom": (legacy_boom, "Awaria", "Zawsze zawodzi.", core.schema({}), {}, None),
        "danaco_arg": (legacy_arg, "Argument", "Wymaga tekstu.", core.schema({"text": {"type": "string", "description": "Tekst."}},
                                                                            ["text"]), {}, None),
        "danaco_read": core.ToolSpec(
            "danaco_read", read, "Odczyt", "Czyta plik.\n\n# Instrukcje\n- Podaj file_path.\n\nNIE należy czytać sekretów.",
            {"file_path": {"type": "string", "description": "Ścieżka pliku. Domyślnie brak."},
             "offset": {"type": "integer", "description": "Pierwszy wiersz. Domyślnie 1."},
             "ranges": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}},
                        "description": "Zakresy wierszy. Domyślnie brak."}},
            ["file_path"], {"readOnlyHint": True}, {"lines": {"type": "integer"}, "size": {"type": "integer"},
                                                    "sha256": {"type": "string"}}, "read", levels={"ranges": "S"}),
        "danaco_write": core.ToolSpec(
            "danaco_write", write, "Zapis", "Zapisuje plik.\n\n# Instrukcje\n- Podaj file_path.\n\nNIE należy nadpisywać.",
            {"file_path": {"type": "string", "description": "Ścieżka pliku. Domyślnie brak."},
             "content": {"type": "string", "description": "Treść pliku. Domyślnie brak."}}, ["file_path", "content"], {"readOnlyHint": False},
            {"bytes": {"type": "integer"}, "sha8": {"type": "string"}}, "write"),
        "danaco_shell": core.ToolSpec(
            "danaco_shell", shell, "Powłoka", "Wykonuje polecenie.\n\n# Instrukcje\n- Podaj command.\n\nNIE należy.",
            {"command": {"type": "string", "description": "Polecenie. Domyślnie brak."},
             "format": {"type": "string", "description": "Własny rodzaj treści. Domyślnie text."}}, ["command"], {"readOnlyHint": False},
            {"exitCode": {"type": "integer"}, "output_lines": {"type": "integer"}}, "exec"),
    }


class ServerCase(unittest.TestCase):
    """Przygotowuje wspólne środowisko testu: osobne katalogi tymczasowe i serwer próbny wysyłający odpowiedzi do listy."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.env = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "out"), "CLAUDE_CODE_SESSION_ID": "sess-test",
            "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"), "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache"),
            "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"})
        self.env.start()
        os.environ.pop("MAX_MCP_OUTPUT_TOKENS", None)
        for name in [n for n in os.environ if n.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_"))
                     and n not in ("DANACO_CODE_MCP_CORE_RESULTS_DIR", "DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_CORE_CACHE_DIR",
                                  "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT")]:
            os.environ.pop(name)
        self.out: list = []
        self.calls: list = []
        self.server = core.Server("danaco-test-mcp", "9.9", lambda: sample_tools(self.calls), "Instrukcje próbne.", area="FILES",
                                  emit=self.out.append, known_errors=(KeyError,))

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def call(self, name: str, arguments=None, id_=7) -> dict:
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
                           sync=True)
        self.assertEqual(len(self.out), 1)
        return self.out[0]

    def result(self, name: str, arguments=None) -> dict:
        return self.call(name, arguments)["result"]

    def text(self, name: str, arguments=None) -> str:
        return core.strip_mark(self.result(name, arguments)["content"][0]["text"])


class ArgumentTests(unittest.TestCase):
    def test_text_argument(self):
        self.assertEqual(core.text_argument({"a": "  x "}, "a"), "x")
        self.assertEqual(core.text_argument({"a": "   "}, "a"), "")
        self.assertEqual(core.text_argument({}, "a"), "")
        for arg, message in (({}, "Pole a jest wymagane."), ({"a": 3}, "Pole a musi być napisem."),
                             ({"a": "x"}, "Pole a musi mieć od 2 do 5 znaków; podano 1.")):
            with self.subTest(arg=arg), self.assertRaises(core.ArgumentError) as caught:
                core.text_argument(arg, "a", required=True, low=2, high=5)
            self.assertEqual(str(caught.exception), message)

    def test_number_and_integer_argument_keep_each_server_semantics(self):
        self.assertEqual(core.number_argument({"n": "7"}, "n", 1, 0, 10), 7)
        self.assertEqual(core.number_argument({"n": "7.5"}, "n", 1, 0, 10, integer=False), 7.5)
        with self.assertRaises(core.ArgumentError) as caught:
            core.number_argument({"n": "x"}, "n", 1, 0, 10)
        self.assertEqual(str(caught.exception), "Pole n musi być liczbą od 0 do 10.")
        with self.assertRaises(core.ArgumentError) as caught:
            core.integer_argument({"n": "x"}, "n", 1, 0, 10)
        self.assertEqual(str(caught.exception), "Pole n musi być liczbą całkowitą od 0 do 10.")
        for function in (core.number_argument, core.integer_argument):
            with self.assertRaises(core.ArgumentError) as caught:
                function({"n": 99}, "n", 1, 0, 10)
            self.assertEqual(str(caught.exception), "Pole n musi mieścić się w zakresie od 0 do 10; podano 99.")
            with self.assertRaises(core.ArgumentError):
                function({"n": True}, "n", 1, 0, 10)

    def test_boolean_and_choice_argument(self):
        self.assertIs(core.boolean_argument({"b": "TRUE"}, "b", False), True)
        self.assertIsNone(core.boolean_argument({}, "b", None, allow_none=True))
        with self.assertRaises(core.ArgumentError):
            core.boolean_argument({"b": None}, "b", True)
        with self.assertRaises(core.ArgumentError):
            core.boolean_argument({"b": "tak"}, "b", True)
        self.assertEqual(core.choice_argument({"c": ""}, "c", ("x", "y"), "x"), "x")
        with self.assertRaises(core.ArgumentError) as caught:
            core.choice_argument({"c": "z"}, "c", ("x", "y"), "x")
        self.assertEqual(str(caught.exception), "Pole c przyjmuje wyłącznie wartości: x, y; podano 'z'.")
        with self.assertRaises(core.ArgumentError):
            core.choice_argument({"c": None}, "c", ("x", "y"), "x", blank_default=False)

    def test_schema_key_order_styles(self):
        props = {"a": {"type": "string"}}
        self.assertEqual(list(core.schema(props, ["a"])), ["type", "properties", "required", "additionalProperties"])
        self.assertEqual(list(core.schema(props)), ["type", "properties", "additionalProperties"])
        self.assertEqual(list(core.schema(props, always_required=True)), ["type", "properties", "required", "additionalProperties"])
        self.assertEqual(list(core.schema(props, ["a"], required_first=False)), ["type", "properties", "additionalProperties", "required"])


class SettingsTests(unittest.TestCase):
    def test_hierarchy_call_over_area_over_core_over_default(self):
        env = {"DANACO_CODE_MCP_FILES_READ_MAX_LINES": "100", "DANACO_CODE_MCP_CORE_READ_MAX_LINES": "50"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(core.setting("FILES", "READ_MAX_LINES", 7, 2000, "int"), 7)
            self.assertEqual(core.setting("FILES", "READ_MAX_LINES", None, 2000, "int"), 100)
            self.assertEqual(core.setting("WEB", "READ_MAX_LINES", None, 2000, "int"), 50)
            self.assertEqual(core.setting("WEB", "OTHER", None, 9, "int"), 9)
            self.assertEqual(core.setting("FILES", "READ_MAX_LINES", "", 2000, "int"), 100)

    def test_invalid_value_falls_back_and_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {
                "DANACO_CODE_MCP_FILES_X": "abc", "DANACO_CODE_MCP_CORE_X": "5", "DANACO_CODE_MCP_CORE_AUDIT_FILE": f"{tmp}/a.jsonl"}):
            self.assertEqual(core.setting("FILES", "X", None, 1, "int"), 5)
            self.assertEqual(core.setting("FILES", "Y", None, 1, "int"), 1)
            os.environ.pop("DANACO_CODE_MCP_CORE_X")
            self.assertEqual(core.setting("FILES", "X", None, 1, "int"), 1)
            events = [json.loads(line) for line in Path(f"{tmp}/a.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([e["variable"] for e in events], ["DANACO_CODE_MCP_FILES_X"] * 2)
            self.assertNotIn("abc", Path(f"{tmp}/a.jsonl").read_text(encoding="utf-8"))

    def test_kinds(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_B": "tak", "DANACO_CODE_MCP_CORE_L": "a, b:c d", "DANACO_CODE_MCP_CORE_C": "bad"}):
            self.assertIs(core.setting("CORE", "B", None, False, "bool"), True)
            self.assertEqual(core.setting("CORE", "L", None, [], "list"), ["a", "b", "c", "d"])
            self.assertEqual(core.setting("CORE", "C", None, "x", choices=("x", "y")), "x")

    def test_area_head_and_allowed_tools(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_ENABLED": "0", "DANACO_CODE_MCP_FILES_TOOLS_ALLOWED": "danaco_read, danaco_glob",
                                         "DANACO_CODE_MCP_FILES_TOOLS_FILTER_ENABLED": "1"}):
            self.assertFalse(core.area_enabled("WEB"))
            self.assertTrue(core.area_enabled("FILES"))
            self.assertTrue(core.area_enabled("CORE"))
            self.assertEqual(core.allowed_tools("FILES"), ("danaco_read", "danaco_glob"))
            self.assertIsNone(core.allowed_tools("SHELL"))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_TOOLS_ALLOWED": "danaco_read"}):
            self.assertIsNone(core.allowed_tools("FILES"))  # Lista bez głowy grupy nie obowiązuje.

    def test_read_tool_hint(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_CORE_READ_TOOL", None)
            self.assertEqual(core.read_tool_hint(), "mcp__Danaco__Read")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_READ_TOOL": "mcp__other-server__reader"}):
            self.assertEqual(core.read_tool_hint(), "mcp__other-server__reader")


class OverflowTests(unittest.TestCase):
    def test_deliver_overflow_to_private_file_with_read_tool_name(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {
                "TMPDIR": tmp, "DANACO_CODE_MCP_CORE_READ_TOOL": "mcp__danaco-files-mcp__danaco_read"}):
            text = "\n".join(f"wiersz {i:05d}" for i in range(2000))
            result = core.deliver(text, "test", directory_name="danaco-programs-results")
            self.assertLessEqual(len(result.split("\n[… pokazano")[0]), core.RESULT_LIMIT)
            self.assertIn("(odczytaj plik narzędziem mcp__danaco-files-mcp__danaco_read)", result)
            path = Path(result.split("pełna treść: ")[1].split(" (odczytaj")[0])
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.name, "danaco-programs-results")
            self.assertEqual(core.deliver("krótki", "t"), "krótki")

    def test_finalize_text(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"TMPDIR": tmp}):
            text, cut, path = core.finalize_text("\n".join(["linia"] * 100), 100, "x")
            self.assertTrue(cut)
            self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, plik=.+\]$")
            self.assertEqual(Path(path).read_text(encoding="utf-8").count("\n"), 99)


class ProtocolTests(ServerCase):
    def test_initialize_ping_list_and_errors(self):
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}, sync=True)
        self.server.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"}, sync=True)
        self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, sync=True)
        self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "inne"}, sync=True)
        self.server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "danaco_nic"}}, sync=True)
        self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}, sync=True)
        self.assertEqual(len(self.out), 5)  # Powiadomienie bez id nie ma odpowiedzi.
        init, ping, unknown_method, unknown_tool, listing = self.out
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init["result"]["serverInfo"], {"name": "danaco-test-mcp", "version": "9.9"})
        self.assertEqual(init["result"]["instructions"], "Instrukcje próbne.")
        self.assertEqual(ping["result"], {})
        self.assertEqual(unknown_method["error"]["code"], -32601)
        self.assertEqual(unknown_tool["error"]["code"], -32602)
        self.assertIn("danaco_echo, danaco_boom", unknown_tool["error"]["message"])
        self.assertEqual([t["name"] for t in listing["result"]["tools"]], list(sample_tools()))

    def test_legacy_tool_results_and_errors(self):
        self.assertEqual(self.result("danaco_echo", {"text": "hej"}), marked("echo hej", False))
        unknown = self.result("danaco_echo", {"inne": 1})
        self.assertTrue(unknown["isError"])
        self.assertEqual(core.strip_mark(unknown["content"][0]["text"]), "Błąd argumentów: Pola inne nie należą do narzędzia. Dozwolone pola: text.")
        self.assertEqual(self.text("danaco_arg", {}), "Błąd argumentów: Pole text jest wymagane.")
        self.assertEqual(self.text("danaco_boom"), "Błąd: RuntimeError: awaria narzędzia")
        self.assertEqual(self.text("danaco_echo") , "echo ")
        self.out.clear()
        self.server.call_tool(1, "danaco_echo", [1])
        self.assertEqual(core.strip_mark(self.out[0]["result"]["content"][0]["text"]), "Błąd argumentów: Argumenty narzędzia muszą być obiektem JSON.")

    def test_gate_refuses_before_call_and_known_errors(self):
        server = core.Server("s", "1", lambda: sample_tools(), "i", gate=lambda name: "Błąd: wyłączone." if name == "danaco_echo" else None,
                             emit=self.out.append, known_errors=(RuntimeError,))
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_echo", "arguments": {}}}, sync=True)
        server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "danaco_boom", "arguments": {}}}, sync=True)
        self.assertEqual(self.out[0]["result"], marked("Błąd: wyłączone.", True))
        self.assertEqual(core.strip_mark(self.out[1]["result"]["content"][0]["text"]), "Błąd: awaria narzędzia")

    def test_structured_tuple_result_uses_is_error_callback(self):
        tools = {"danaco_t": (lambda arg: ("tekst", {"type": "error"}), "T", "Opis.", core.schema({}), {}, {"type": "object"})}
        server = core.Server("s", "1", lambda: tools, "i", emit=self.out.append, is_error=lambda data: data["type"] == "error")
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_t", "arguments": {}}}, sync=True)
        self.assertEqual(list(self.out[0]["result"]), ["content", "structuredContent", "isError", "_meta"])
        self.assertTrue(self.out[0]["result"]["isError"])


class SubprocessProtocolTests(unittest.TestCase):
    """Wątek na wywołanie i OUTPUT_LOCK: dwa równoległe wywołania nie mieszają stdout; powiadomienia bez id; zły JSON."""

    def run_server(self, messages: list[str]) -> tuple[list[dict], float]:
        script = textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(MCP)!r})
            from danaco_core import mcp_core as core
            def slow(arg):
                time.sleep(0.4)
                return "x" * 5000 + str(arg.get("n"))
            tools = lambda: {{"danaco_slow": (slow, "Wolne", "Opis.", core.schema({{"n": {{"type": "integer", "description": "N."}}}}), {{}}, None)}}
            core.Server("s", "1", tools, "i").serve()
        """)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server.py"
            path.write_text(script, encoding="utf-8")
            env = dict(os.environ, DANACO_CODE_MCP_ENVIRONMENT_FILTERED="1")
            started = time.time()
            output = subprocess.run([sys.executable, str(path)], input="\n".join(messages) + "\n", text=True, capture_output=True,
                                    env=env, timeout=30, check=True).stdout
        return [json.loads(line) for line in output.splitlines()], time.time() - started

    def test_parallel_calls_do_not_mix_output(self):
        calls = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "danaco_slow", "arguments": {"n": i}}})
                 for i in range(1, 5)]
        responses, elapsed = self.run_server(calls)
        self.assertEqual(sorted(r["id"] for r in responses), [1, 2, 3, 4])
        for response in responses:
            self.assertTrue(core.strip_mark(response["result"]["content"][0]["text"]).endswith(str(response["id"])))
            self.assertEqual(len(core.strip_mark(response["result"]["content"][0]["text"])), 5001)
        self.assertLess(elapsed, 1.6)  # Cztery wywołania po 0,4 s wykonują się równolegle.

    def test_notifications_bad_json_and_batch(self):
        responses, _ = self.run_server(['{"jsonrpc":"2.0","method":"notifications/initialized"}', "nie-json",
                                        json.dumps([{"jsonrpc": "2.0", "id": 9, "method": "ping"}])])
        self.assertEqual(sorted(str(r.get("id")) for r in responses), ["9", "None"])
        self.assertEqual(next(r for r in responses if r.get("id") is None)["error"]["code"], -32700)


class ToolSpecSchemaTests(ServerCase):
    def definition(self, level: str, name: str = "danaco_read") -> dict:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": level}):
            return next(t for t in self.server.tools_list() if t["name"] == name)

    def test_levels_basic_standard_full(self):
        basic = set(self.definition("basic")["inputSchema"]["properties"])
        standard = set(self.definition("standard")["inputSchema"]["properties"])
        full = set(self.definition("full")["inputSchema"]["properties"])
        self.assertEqual(basic, {"file_path", "offset", "verbosity"})
        self.assertEqual(standard, basic | {"ranges", "fields", "format", "unchanged_since", "save_to"})
        self.assertEqual(full, standard | {"meta", "budget_tokens"})
        self.assertLess(len(json.dumps(self.definition("basic"))), len(json.dumps(self.definition("standard"))))

    def test_matrix_per_tool_and_format_collision(self):
        write = set(self.definition("full", "danaco_write")["inputSchema"]["properties"])
        self.assertEqual(write, {"file_path", "content", "verbosity", "meta", "note"})
        shell = self.definition("full", "danaco_shell")["inputSchema"]["properties"]
        self.assertIn("result_format", shell)
        self.assertEqual(shell["format"]["description"], "Własny rodzaj treści. Domyślnie text.")
        self.assertNotIn("cursor", self.definition("full")["inputSchema"]["properties"])

    def test_schema_shape_and_required_envelope(self):
        for level in ("basic", "standard", "full"):
            definition = self.definition(level)
            self.assertIs(definition["inputSchema"]["additionalProperties"], False)
            self.assertEqual(definition["inputSchema"]["required"], ["file_path"])
            self.assertEqual(definition["outputSchema"]["required"], ["ok"])
            self.assertTrue({"ok", "meta", "digest", "saved_to", "unchanged", "etag", "next_cursor", "error", "activity", "lines"}
                            <= set(definition["outputSchema"]["properties"]))

    def test_common_field_descriptions_are_short_sentences_with_default(self):
        for field, (definition, _) in core.COMMON_FIELDS.items():
            with self.subTest(field=field):
                self.assertLessEqual(len(definition["description"]), 80)
                self.assertRegex(definition["description"], r"^[A-ZĄĆĘŁŃÓŚŹŻ].*\.$")
                self.assertIn("Domyślnie", definition["description"])

    def test_schema_compact_off_extends_descriptions(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_COMPACT": "0", "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            description = self.server.tools_list()[3]["inputSchema"]["properties"]["fields"]["description"]
        self.assertGreater(len(description), 80)

    def test_field_beyond_level_is_rejected_with_hint(self):
        result = self.result("danaco_read", {"file_path": "a", "meta": "full"})
        self.assertTrue(result["isError"])
        self.assertIn("dostępne na poziomie full", core.strip_mark(result["content"][0]["text"]))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertFalse(self.result("danaco_read", {"file_path": "a", "meta": "full"})["isError"])

    def test_unknown_field_rejected(self):
        result = self.result("danaco_read", {"file_path": "a", "zmyslone": 1})
        self.assertTrue(result["isError"])
        self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith("ERR invalid_argument: Pola zmyslone nie należą do narzędzia."))


class ToolSpecResultTests(ServerCase):
    def test_default_result_clean_text_and_envelope(self):
        result = self.result("danaco_read", {"file_path": "/a/b"})
        self.assertEqual(result["content"], [{"type": "text", "text": core.MARK_SHORT + "\n" + BODY}])
        data = result["structuredContent"]
        self.assertTrue(data["ok"])
        self.assertEqual((data["lines"], data["etag"], data["meta"]["tool"]), (2, cache.etag(BODY), "danaco_read"))
        self.assertEqual(set(data["meta"]), {"tool", "elapsed_ms", "cached", "truncated", "etag"})
        self.assertEqual(core.check_against_schema(data, sample_tools()["danaco_read"].output_schema()), [])
        self.assertNotIn("@ ", core.strip_mark(result["content"][0]["text"]))

    def test_verbosity_modes(self):
        self.assertTrue(self.text("danaco_read", {"file_path": "/a", "verbosity": "verbose"}).startswith("@ read "))
        self.assertEqual(self.text("danaco_write", {"file_path": "/a", "content": "x", "verbosity": "quiet"}), "OK 1a2b3c4d 5B")
        self.assertEqual(self.text("danaco_write", {"file_path": "/a", "content": "x"}), "OK 1a2b3c4d 5B +1-0")
        self.assertEqual(self.text("danaco_read", {"file_path": "/a", "verbosity": "quiet"}), BODY)

    def test_format_json_markdown_compact(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            text = self.text("danaco_read", {"file_path": "/a", "format": "json"})
            self.assertEqual(json.loads(text), {k: v for k, v in self.result("danaco_read", {"file_path": "/a"})["structuredContent"].items()
                                                if k not in ("meta", "activity", "danaco")})
            self.assertNotIn('": ', text)
            self.assertNotIn('", ', text)
            self.assertEqual(self.text("danaco_read", {"file_path": "/a", "format": "compact"}), BODY)

    def test_env_defaults_for_verbosity_and_format(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_VERBOSITY": "verbose"}):
            self.assertTrue(self.text("danaco_read", {"file_path": "/a"}).startswith("@ read"))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_TEXT_MODE": "summary"}):
            self.assertEqual(self.text("danaco_write", {"file_path": "/a", "content": "x"}), "OK 1a2b3c4d 5B +1-0")

    def test_meta_levels(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            none = self.result("danaco_read", {"file_path": "/a", "meta": "none"})["structuredContent"]
            full = self.result("danaco_read", {"file_path": "/a", "meta": "full"})["structuredContent"]["meta"]
        self.assertNotIn("meta", none)
        self.assertTrue({"version", "request_id", "session", "bytes_out", "est_tokens", "saved_tokens_est", "limits_hit",
                         "hidden_by_policy"} <= set(full))
        self.assertEqual((full["version"], full["session"], full["request_id"]), ("9.9", "sess-test", "7"))

    def test_unchanged_since_returns_no_content_for_matching_etag(self):
        first = self.result("danaco_read", {"file_path": "/a"})["structuredContent"]["etag"]
        again = self.result("danaco_read", {"file_path": "/a", "unchanged_since": first})
        self.assertEqual(core.strip_mark(again["content"][0]["text"]), f"= {first}")
        self.assertEqual({k: v for k, v in again["structuredContent"].items() if k in ("ok", "unchanged", "etag", "lines")},
                         {"ok": True, "unchanged": True, "etag": first})
        other = self.result("danaco_read", {"file_path": "/a", "unchanged_since": "000000000000"})
        self.assertEqual(core.strip_mark(other["content"][0]["text"]), BODY)
        self.assertNotIn("unchanged", other["structuredContent"])
        self.assertEqual(core.strip_mark(self.result("danaco_read", {"file_path": "/a", "unchanged_since": "none"})["content"][0]["text"]), BODY)

    def test_dedupe_modes(self):
        etag = cache.etag(BODY)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DEDUPE": "off"}):
            self.assertEqual(self.text("danaco_read", {"file_path": "/a", "unchanged_since": etag}), BODY)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DEDUPE": "auto"}):
            self.assertEqual(self.text("danaco_read", {"file_path": "/auto"}), BODY)
            repeated = self.text("danaco_read", {"file_path": "/auto"})
            self.assertTrue(repeated.startswith(f"= {etag}\nhint: "))
            self.assertEqual(self.text("danaco_read", {"file_path": "/auto", "unchanged_since": "none"}), BODY)

    def test_fields_select_and_validate(self):
        result = self.result("danaco_read", {"file_path": "/a", "fields": ["lines"]})
        data = result["structuredContent"]
        self.assertEqual({k: v for k, v in data.items() if k not in ("meta", "activity", "danaco")}, {"ok": True, "lines": 2})
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), "lines=2")
        bad = self.result("danaco_read", {"file_path": "/a", "fields": ["nieznane"]})
        self.assertTrue(bad["isError"])
        self.assertTrue(core.strip_mark(bad["content"][0]["text"]).startswith("ERR invalid_argument: Pole fields wskazuje nieznane pole nieznane. Dozwolone: "))
        self.assertTrue(self.result("danaco_read", {"file_path": "/a", "fields": "lines"})["isError"])

    def test_save_to_writes_file_and_returns_only_path(self):
        result = self.result("danaco_read", {"file_path": "/a", "save_to": "r/read.txt"})
        saved = self.root / "out" / "sess-test" / "files" / "r" / "read.txt"
        self.assertEqual(saved.read_text(encoding="utf-8"), core.MARK_FULL + "\n" + BODY)
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), f"OK {saved} {len((core.MARK_FULL + "\n" + BODY).encode())}B\n{BODY}")
        data = result["structuredContent"]
        self.assertEqual({k: v for k, v in data.items() if k not in ("meta", "activity", "digest", "danaco")},
                         {"ok": True, "saved_to": str(saved), "etag": cache.etag(BODY)})
        quiet = self.text("danaco_read", {"file_path": "/a", "save_to": "r/q.txt", "verbosity": "quiet"})
        self.assertEqual(quiet.count("\n"), 0)
        outside = self.result("danaco_read", {"file_path": "/a", "save_to": "../../zle.txt"})
        self.assertTrue(outside["isError"])
        self.assertTrue(core.strip_mark(outside["content"][0]["text"]).startswith("ERR invalid_argument:"))

    def test_budget_tokens_cuts_text_and_points_to_file(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            result = self.result("danaco_read", {"file_path": "big", "budget_tokens": 100})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertLessEqual(len(text.split("\n…[")[0]), 400)
        self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, plik=.+read-.+\.txt\]$")
        meta = result["structuredContent"]["meta"]
        self.assertTrue(meta["truncated"])

    def test_result_limit_applies_without_budget(self):
        result = self.result("danaco_read", {"file_path": "big"})
        self.assertLessEqual(len(core.strip_mark(result["content"][0]["text"])), core.RESULT_LIMIT + 200)
        self.assertTrue(result["structuredContent"]["meta"]["truncated"])

    def test_no_echo_of_input_in_structured_data(self):
        data = self.result("danaco_shell", {"command": "echo pelne-polecenie-uzytkownika"})["structuredContent"]
        self.assertNotIn("command", data)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ECHO_INPUT": "1", "DANACO_CODE_MCP_CORE_CLEAN_STRICT": "0"}):
            self.assertIn("command", self.result("danaco_shell", {"command": "echo x"})["structuredContent"])

    def test_pagination_via_cursor_snapshots(self):
        cursor = self.server.snapshots.put(list("abcde"))
        items, _next, total = self.server.snapshots.page(cursor, 2)
        self.assertEqual((items, total), (["a", "b"], 5))


class ErrorTests(ServerCase):
    def err(self, file_path: str) -> tuple[dict, str]:
        result = self.result("danaco_read", {"file_path": file_path})
        self.assertTrue(result["isError"])
        self.assertFalse(result["structuredContent"]["ok"])
        return result["structuredContent"]["error"], core.strip_mark(result["content"][0]["text"])

    def test_tool_error_is_compact_with_hint(self):
        error, text = self.err("missing")
        self.assertEqual(error["code"], "not_found")
        self.assertEqual(text, 'ERR not_found: Plik nie istnieje.\nhint: Sprawdź ścieżkę, np. file_path="/a/b".')

    def test_policy_denied_maps_to_protected_path_without_details(self):
        error, text = self.err("protected")
        self.assertEqual(error["code"], "protected_path")
        self.assertTrue(text.startswith("ERR protected_path: "))
        self.assertNotIn("protected", text.replace("protected_path", "").replace("Ścieżka chroniona", ""))

    def test_cursor_expired_and_internal_codes(self):
        self.assertEqual(self.err("expired")[0]["code"], "cursor_expired")
        error, text = self.err("boom")
        self.assertEqual(error["code"], "internal")
        self.assertNotIn("Traceback", text)

    def test_all_codes_are_in_closed_list(self):
        for code in ("permission", "exists", "loop", "network", "not_found", "protected_path", "stale", "no_match", "ambiguous", "too_large", "binary", "timeout", "cursor_expired",
                     "disabled", "invalid_argument", "limit", "ssrf_blocked"):
            self.assertIn(code, core.ERROR_CODES)
        self.assertEqual(core.ToolError("nieznany", "m").code, "internal")

    def test_new_codes_are_kept_and_mapped_to_statuses(self):
        for code, status in (("permission", "denied"), ("exists", "error"), ("loop", "error"), ("network", "error")):
            with self.subTest(code=code):
                result = self.run_code(code)
                self.assertEqual(result["structuredContent"]["error"]["code"], code)
                self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith(f"ERR {code}: "))
                self.assertEqual(result["structuredContent"]["activity"]["status"], status)
        self.assertEqual(self.run_code("nieznany")["structuredContent"]["error"]["code"], "internal")

    def run_code(self, code: str) -> dict:
        spec = core.ToolSpec("danaco_read", lambda arg, ctx: (_ for _ in ()).throw(core.ToolError(code, "Błąd próbny.")), "Odczyt",
                             "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.", {}, [], {"readOnlyHint": True})
        server = core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)
        self.out.clear()
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": {}}}, sync=True)
        return self.out[0]["result"]

    def test_error_lines_have_bounded_length(self):
        long_error = core.ToolError("limit", "x" * 900, "h" * 500)
        env = {"error": {"code": long_error.code, "message": long_error.message, "hint": long_error.hint}}
        lines = core.render_text(core.ToolResult(), env, "text", "normal", "render", None).split("\n")
        self.assertLessEqual(len(lines[0]), 400 + len("ERR limit: "))
        self.assertLessEqual(len(lines[1]), 200 + len("hint: "))

    def test_area_disabled_and_account_filter(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_ENABLED": "0"}):
            error, _ = self.err("/a")
            self.assertEqual(error["code"], "disabled")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_TOOLS_ALLOWED": "danaco_glob", "DANACO_CODE_MCP_FILES_TOOLS_FILTER_ENABLED": "1"}):
            error, _ = self.err("/a")
            self.assertEqual(error["code"], "disabled")
            self.assertEqual(len([t for t in self.server.tools_list()]), len(sample_tools()))  # Lista pozostaje pełna.
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_TOOLS_ALLOWED": "danaco_read", "DANACO_CODE_MCP_FILES_TOOLS_FILTER_ENABLED": "1"}):
            self.assertFalse(self.result("danaco_read", {"file_path": "/a"})["isError"])


class ActivityIntegrationTests(ServerCase):
    def events(self) -> list[dict]:
        path = self.root / "out" / "sess-test" / "activity.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_every_call_emits_one_event_and_activity_field(self):
        result = self.result("danaco_read", {"file_path": "/src/a.py"})
        results = result["structuredContent"]["activity"]
        events = self.events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0], results)
        self.assertEqual((results["tool"], results["kind"], results["status"], results["target"], results["digest"]),
                         ("read", "read", "ok", "/src/a.py", "Odczytano 2 wiersze"))
        self.assertRegex((self.root / "out" / "sess-test" / "activity.md").read_text(encoding="utf-8").splitlines()[1], ROW_RE)

    def test_statuses_for_error_denied_unchanged(self):
        self.result("danaco_read", {"file_path": "missing"})
        self.result("danaco_read", {"file_path": "protected"})
        self.result("danaco_read", {"file_path": "/a", "unchanged_since": cache.etag(BODY)})
        self.assertEqual([e["status"] for e in self.events()], ["error", "denied", "unchanged"])
        self.assertEqual(self.events()[1]["digest"], "Ścieżka chroniona")

    def test_activity_level_mutations_skips_reads(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL": "mutations"}):
            self.result("danaco_read", {"file_path": "/a"})
            self.result("danaco_write", {"file_path": "/a", "content": "x"})
        self.assertEqual([e["tool"] for e in self.events()], ["write"])

    def test_activity_view_disabled_leaves_no_files_and_no_field(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW": "0"}):
            result = self.result("danaco_read", {"file_path": "/a"})
        self.assertNotIn("activity", result["structuredContent"])
        self.assertEqual(self.events(), [])

    def test_text_block_for_user_only_when_enabled(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK": "1"}):
            content = self.result("danaco_read", {"file_path": "/a"})["content"]
        self.assertEqual(len(content), 2)
        self.assertEqual(content[1]["annotations"], {"audience": ["user"]})
        self.assertEqual(len(self.result("danaco_read", {"file_path": "/a"})["content"]), 1)

    def user_blocks(self, name: str, arguments: dict, **values: str) -> int:
        """Zwraca liczbę bloków dla użytkownika (annotations.audience = user) w wyniku przy ACTIVITY_VIEW_BLOCK=1 i podanych zmiennych."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK": "1", **values}):
            content = self.result(name, arguments)["content"]
        return sum(1 for block in content if block.get("annotations") == {"audience": ["user"]})

    def test_block_on_errors_attaches_the_block_only_to_failed_events(self):
        errors = {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON": "errors"}
        self.assertEqual(self.user_blocks("danaco_read", {"file_path": "/a"}, **errors), 0)
        self.assertEqual(self.user_blocks("danaco_read", {"file_path": "protected"}, **errors), 1)

    def test_block_on_mutations_attaches_the_block_only_to_changing_operations(self):
        mutations = {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON": "mutations"}
        self.assertEqual(self.user_blocks("danaco_write", {"file_path": "/a", "content": "x"}, **mutations), 1)
        self.assertEqual(self.user_blocks("danaco_read", {"file_path": "/a"}, **mutations), 0)

    def test_block_on_all_and_unset_keep_the_block_for_every_event(self):
        for values in ({}, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON": "all"}, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON": "nieznana"}):
            self.assertEqual(self.user_blocks("danaco_read", {"file_path": "/a"}, **values), 1, values)
            self.assertEqual(self.user_blocks("danaco_read", {"file_path": "protected"}, **values), 1, values)

    def test_block_on_has_no_effect_without_the_view_block_switch(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON": "all"}):
            self.assertEqual(len(self.result("danaco_read", {"file_path": "/a"})["content"]), 1)

    def test_start_event_for_long_operation(self):
        slow = core.ToolSpec("danaco_shell", lambda arg, ctx: (time.sleep(0.3), core.ToolResult(text="x"))[1], "P", "Opis.",
                             {"command": {"type": "string", "description": "Polecenie."}}, ["command"], {}, {}, "exec")
        server = core.Server("s", "1", lambda: {"danaco_shell": slow}, "i", area="SHELL", emit=self.out.append)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_START_AFTER_MS": "100"}):
            server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_shell",
                                                                                          "arguments": {"command": "sleep 1"}}}, sync=True)
        phases = [(e["phase"], e["status"]) for e in self.events()]
        self.assertEqual(phases, [("start", "running"), ("end", "ok")])


class EnvironmentFilterTests(unittest.TestCase):
    """Nazwy naturalne zmiennych sterujących przechodzą filtr, realne poświadczenia nadal odpadają."""

    CONTROL = ("DANACO_CODE_MCP_CORE_BUDGET_TOKENS", "DANACO_CODE_MCP_FILES_SECRETS_PATHS", "DANACO_CODE_MCP_FILES_PATHS_PROTECTED",
               "DANACO_CODE_MCP_CORE_ETAG_LEN", "DANACO_CODE_MCP_CORE_ENABLED", "DANACO_CODE_MCP_FILES_ENABLED",
               "DANACO_CODE_MCP_WEB_SEARCH_ENDPOINT", "DANACO_CODE_MCP_CORE_READ_TOOL", "DANACO_CODE_MCP_FILES_TOOLS_ALLOWED")
    CREDENTIALS = ("ANTHROPIC_API_KEY", "GITHUB_TOKEN", "DANACO_PASSWORD", "DANACO_CODE_CLI_PASSWORD", "CLAUDE_CODE_MESSAGING_TOKEN",
                   "DANACO_CODE_MCP_WEB_SEARCH_API_KEY", "DANACO_CODE_MCP_WEB_SEARCH_TOKEN", "DANACO_CODE_MCP_WEB_SEARCH_APIKEY",
                   "DANACO_CODE_MCP_WEB_SECRET", "DANACO_CODE_MCP_FILES_PRIVATE_KEY", "DANACO_CODE_MCP_CORE_AUTH", "DANACO_CODE_MCP_WEB_PASSWD",
                   "DANACO_CODE_MCP_WEB_CREDENTIAL", "DANACO_CODE_MCP_API_KEY")

    def test_new_control_variables_pass_server_filter(self):
        source = {name: "1" for name in self.CONTROL}
        self.assertEqual(set(mcp_environment.server_environment(source)), set(self.CONTROL))

    def test_real_credentials_are_still_blocked(self):
        source = {name: "tajne" for name in self.CREDENTIALS} | {"PATH": "/usr/bin"}
        self.assertEqual(mcp_environment.server_environment(source), {"PATH": "/usr/bin"})
        for name in self.CREDENTIALS:
            self.assertTrue(mcp_environment.is_credential_name(name), name)

    def test_family_names_blocked_only_on_whole_segment(self):
        for name in ("DANACO_CODE_MCP_CORE_BUDGET_TOKENS", "DANACO_CODE_MCP_FILES_SECRETS_PATHS", "DANACO_CODE_MCP_X_AUTHORS"):
            self.assertFalse(mcp_environment.is_credential_name(name), name)
        self.assertTrue(mcp_environment.is_credential_name("DANACO_CODE_MCP_X_TOKEN"))
        self.assertTrue(mcp_environment.is_credential_name("OUTSIDE_TOKENS"))  # Poza rodziną nadal działa dopasowanie podciągu.

    def test_command_environment_still_drops_control_variables(self):
        env = mcp_environment.command_environment({name: "1" for name in self.CONTROL} | {"PATH": "/usr/bin", "LC_ALL": "C"})
        self.assertEqual(env, {"PATH": "/usr/bin", "LC_ALL": "C"})


class InterfaceTests(ServerCase):
    """Testy obejmują Blocks, is_error, klucze zarezerwowane, nazwy pól w błędach walidacji, ograniczoną pamięć dedupe i tryb błędów."""

    def spec_server(self, handler, **kwargs) -> core.Server:
        spec = core.ToolSpec("danaco_read", handler, "Odczyt", "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.",
                             {"file_path": {"type": "string", "description": "Ścieżka. Domyślnie brak."}}, ["file_path"], {"readOnlyHint": True},
                             {"exitCode": {"type": "integer"}, "identical": {"type": "boolean"}}, "read", **kwargs)
        return core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)

    def run_spec(self, handler, arguments=None) -> dict:
        self.out.clear()
        self.spec_server(handler).handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                          "params": {"name": "danaco_read", "arguments": arguments or {"file_path": "/a"}}}, sync=True)
        return self.out[0]["result"]

    def test_blocks_follow_text_block_only_without_error(self):
        image = {"type": "image", "data": "aGVq", "mimeType": "image/png"}
        result = self.run_spec(lambda arg, ctx: core.ToolResult(text="opis", blocks=[image]))
        self.assertEqual(result["content"], [{"type": "text", "text": core.MARK_SHORT + "\nopis"}, image])
        self.assertFalse(result["isError"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK": "1"}):
            content = self.run_spec(lambda arg, ctx: core.ToolResult(text="opis", blocks=[image]))["content"]
        self.assertEqual([c["type"] for c in content], ["text", "image", "text"])
        for failing in (lambda arg, ctx: (_ for _ in ()).throw(core.ToolError("not_found", "Brak.")),
                        lambda arg, ctx: core.ToolResult(text="x", blocks=[image], is_error=True)):
            self.assertEqual(len(self.run_spec(failing)["content"]), 1)

    def test_blocks_are_not_attached_to_unchanged_or_saved_answers(self):
        image = {"type": "image", "data": "aGVq", "mimeType": "image/png"}
        etag = cache.etag("opis")
        handler = lambda arg, ctx: core.ToolResult(text="opis", etag=etag, blocks=[image])
        server = self.spec_server(handler)

        def call(arguments: dict) -> list:
            self.out.clear()
            server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": arguments}},
                          sync=True)
            return self.out[0]["result"]["content"]

        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertEqual(len(call({"file_path": "/a"})), 2)
            self.assertEqual(call({"file_path": "/a", "unchanged_since": etag}), [{"type": "text", "text": core.MARK_SHORT + f"\n= {etag}"}])
            saved = call({"file_path": "/a", "save_to": "x/opis.txt"})
            self.assertEqual(len([block for block in saved if block["type"] != "resource_link"]), 1)  # Odnośnik do pliku save_to dochodzi po tekście.
            self.assertTrue(core.strip_mark(saved[0]["text"]).startswith("OK "))
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DEDUPE": "auto"}):
                self.assertEqual(len(call({"file_path": "/auto"})), 2)
                repeated = call({"file_path": "/auto"})
                self.assertEqual([c["type"] for c in repeated], ["text"])
                self.assertTrue(core.strip_mark(repeated[0]["text"]).startswith(f"= {etag}"))
                self.assertEqual(len(call({"file_path": "/auto", "unchanged_since": "none"})), 2)

    def test_is_error_sets_flag_and_envelope(self):
        result = self.run_spec(lambda arg, ctx: core.ToolResult(data={"exitCode": 2}, text="wyjście polecenia", is_error=True))
        data = result["structuredContent"]
        self.assertTrue(result["isError"])
        self.assertFalse(data["ok"])
        self.assertEqual((data["exitCode"], core.strip_mark(result["content"][0]["text"])), (2, "wyjście polecenia"))
        self.assertNotIn("error", data)
        self.assertEqual(data["activity"]["status"], "error")
        ok = self.run_spec(lambda arg, ctx: core.ToolResult(data={"exitCode": 0}, text="x"))
        self.assertFalse(ok["isError"])
        self.assertTrue(ok["structuredContent"]["ok"])

    def test_is_error_is_never_replaced_by_unchanged_answer(self):
        etag = cache.etag("x")
        result = self.run_spec(lambda arg, ctx: core.ToolResult(text="x", etag=etag, is_error=True), {"file_path": "/a", "unchanged_since": etag})
        self.assertTrue(result["isError"])
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), "x")

    def test_unchanged_key_in_data_is_reserved_for_the_core(self):
        """Klucz `unchanged` koperty znaczy wyłącznie odpowiedź na unchanged_since; narzędzie używa własnej nazwy (identical)."""
        result = self.run_spec(lambda arg, ctx: core.ToolResult(data={"unchanged": True, "identical": True},
                                                                confirm={"quiet": "OK = ab", "compact": "OK = ab"}))
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), "OK = ab")
        self.assertNotIn("unchanged", result["structuredContent"])
        self.assertIs(result["structuredContent"]["identical"], True)
        events = [json.loads(line) for line in (self.root / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(e.get("event") == "reserved_key" and e["keys"] == ["unchanged"] for e in events))

    def test_validation_errors_name_the_real_field(self):
        for field, value in (("verbosity", "loud"), ("meta", "huge"), ("format", "yaml")):
            with self.subTest(field=field), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
                text = self.text("danaco_read", {"file_path": "/a", field: value})
                self.assertIn(f"Pole {field} przyjmuje wyłącznie wartości", text)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertIn("Pole result_format przyjmuje", self.text("danaco_shell", {"command": "x", "result_format": "yaml"}))

    def test_level_message_names_required_level(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "basic"}):
            self.assertIn("poziomie standard", self.text("danaco_read", {"file_path": "/a", "fields": ["lines"]}))
            self.assertIn("poziomie full", self.text("danaco_read", {"file_path": "/a", "meta": "full"}))

    def test_zero_and_false_values_are_rendered(self):
        self.assertEqual(core.render_json({"ok": True, "exitCode": 0, "timedOut": False, "e": ""}), '{"ok":true,"exitCode":0,"timedOut":false}')
        self.assertEqual(core.render_pairs({"exitCode": 0, "name": "", "n": None}), "exitCode=0")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            result = self.result("danaco_shell", {"command": "x", "result_format": "json"})
            self.assertEqual(json.loads(core.strip_mark(result["content"][0]["text"]))["exitCode"], 0)
            self.assertEqual(self.text("danaco_shell", {"command": "x", "fields": ["exitCode"]}), "exitCode=0")

    def test_dedupe_memory_is_bounded_and_expires(self):
        server = core.Server("s", "1", dict, "i")
        for number in range(core.SEEN_LIMIT + 50):
            server._remember_seen(("t", str(number)), "e", 600)
        self.assertEqual(len(server._seen), core.SEEN_LIMIT)
        self.assertTrue(server._remember_seen(("t", "x"), "e", 600) is False and server._remember_seen(("t", "x"), "e", 600) is True)
        with mock.patch.object(core.time, "time", return_value=time.time() + 1000):
            self.assertFalse(server._remember_seen(("t", "x"), "e", 600))
            self.assertEqual(len(server._seen), 1)

    def test_error_mode_verbose_adds_exception_class(self):
        compact = self.result("danaco_read", {"file_path": "boom"})
        self.assertNotIn("detail", compact["structuredContent"]["error"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ERRORS": "verbose"}):
            verbose = self.result("danaco_read", {"file_path": "boom"})
        self.assertEqual(verbose["structuredContent"]["error"]["detail"], "ValueError")
        self.assertTrue(core.strip_mark(verbose["content"][0]["text"]).endswith("\ndetail: ValueError"))


class ResultLimitTests(ServerCase):
    """Próg przelewu wyniku do pliku liczony z MAX_MCP_OUTPUT_TOKENS, żeby Code CLI nie odrzucił odpowiedzi."""

    def limit(self, **env) -> int:
        with mock.patch.dict(os.environ, env):
            return core.result_limit()

    def test_default_threshold_from_code_cli_limit(self):
        self.assertEqual(self.limit(), 10000)  # Bez zmiennej limit wynosi 25000 tokenów, a sufit 10000 znaków.
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="4000"), 6400)  # 4000 * 2,0 * 0,8.
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="1000"), 1600)
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="100000"), 10000)
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="10"), 500)  # To jest dolna granica.

    def test_conversion_margin_and_ceiling_are_configurable_and_ceiling_wins(self):
        env = {"MAX_MCP_OUTPUT_TOKENS": "4000", "DANACO_CODE_MCP_CORE_CHARS_PER_TOKEN": "1.5", "DANACO_CODE_MCP_CORE_RESULT_MARGIN_PCT": "10"}
        self.assertEqual(self.limit(**env), 5400)
        self.assertEqual(self.limit(**env, DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS="3000"), 3000)
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="40000", DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS="20000"), 20000)
        self.assertEqual(self.limit(MAX_MCP_OUTPUT_TOKENS="abc"), 10000)

    def test_spec_result_of_pessimistic_text_is_cut_below_code_cli_limit(self):
        spec = core.ToolSpec("danaco_read", lambda arg, ctx: core.ToolResult(text="\n".join("x" * 99 for _ in range(400))), "Odczyt",
                             "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.", {}, [], {"readOnlyHint": True})
        server = core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)
        with mock.patch.dict(os.environ, {"MAX_MCP_OUTPUT_TOKENS": "4000"}):
            server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": {}}}, sync=True)
        text = core.strip_mark(self.out[0]["result"]["content"][0]["text"])
        body, control = text.rsplit("\n", 1)
        self.assertLessEqual(len(body), 6400)
        self.assertLess(len(text), 6400 + 200)
        self.assertRegex(control, r"^…\[\+\d+L, plik=.+\]$")
        self.assertTrue(self.out[0]["result"]["structuredContent"]["meta"]["truncated"])

    def test_legacy_deliver_respects_code_cli_limit(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"MAX_MCP_OUTPUT_TOKENS": "4000", "TMPDIR": tmp}):
            result = core.deliver("\n".join("x" * 99 for _ in range(150)), "test", core.RESULT_LIMIT)
        self.assertLessEqual(len(result.split("\n[… pokazano")[0]), 6400)
        self.assertIn("[… pokazano", result)

    def test_code_cli_limit_variable_reaches_server_but_not_commands(self):
        source = {"MAX_MCP_OUTPUT_TOKENS": "4000", "PATH": "/usr/bin", "GITHUB_TOKEN": "x"}
        self.assertEqual(mcp_environment.server_environment(source), {"MAX_MCP_OUTPUT_TOKENS": "4000", "PATH": "/usr/bin"})
        self.assertEqual(mcp_environment.command_environment(source), {"PATH": "/usr/bin"})
        self.assertFalse(mcp_environment.is_credential_name("MAX_MCP_OUTPUT_TOKENS"))


class TextOnlyOutputTests(ServerCase):
    """Domyślnie model dostaje wyłącznie tekst: bez structuredContent i outputSchema; dane trafiają do structured.jsonl."""

    def setUp(self) -> None:
        super().setUp()
        os.environ["DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT"] = "0"
        self.structured_path = self.root / "out" / "sess-test" / "structured.jsonl"

    def records(self) -> list[dict]:
        if not self.structured_path.exists():
            return []
        return [json.loads(line) for line in self.structured_path.read_text(encoding="utf-8").splitlines()]

    def test_spec_response_has_only_text_and_is_error(self):
        result = self.result("danaco_read", {"file_path": "/a"})
        self.assertEqual(result, marked(BODY, False))

    def test_tools_list_has_no_output_schema_by_default_and_has_it_when_enabled(self):
        self.assertTrue(all("outputSchema" not in tool for tool in self.server.tools_list()))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"}):
            tools = {t["name"]: t for t in self.server.tools_list()}
        self.assertEqual(tools["danaco_read"]["outputSchema"]["required"], ["ok"])
        self.assertNotIn("outputSchema", {t["name"]: t for t in self.server.tools_list()}["danaco_read"])

    def test_envelope_is_written_with_request_id_and_tool_name(self):
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": 41, "method": "tools/call",
                            "params": {"name": "danaco_read", "arguments": {"file_path": "/a"}}}, sync=True)
        self.assertNotIn("structuredContent", self.out[0]["result"])
        record = self.records()[0]
        self.assertEqual((record["request_id"], record["tool"], record["session"], record["status"]), ("41", "danaco_read", "sess-test", "ok"))
        data = record["data"]
        self.assertTrue(data["ok"])
        self.assertEqual((data["lines"], data["etag"], data["digest"]), (2, cache.etag(BODY), "Odczytano 2 wiersze"))
        self.assertEqual(data["meta"]["tool"], "danaco_read")
        self.assertNotIn("activity", data)
        self.assertEqual(record["seq"], 1)  # Rekord wiąże się z wierszem dziennika aktywności.

    def test_errors_and_legacy_results_are_recorded_too(self):
        self.result("danaco_read", {"file_path": "missing"})
        tools = {"danaco_t": (lambda arg: ("tekst dla modelu", {"type": "error", "message": "tekst dla modelu"}), "T", "Opis.",
                              core.schema({}), {}, {"type": "object"})}
        legacy = core.Server("s", "1", lambda: tools, "i", emit=self.out.append, is_error=lambda data: data["type"] == "error")
        self.out.clear()
        legacy.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "danaco_t", "arguments": {}}}, sync=True)
        self.assertEqual(self.out[0]["result"], marked("tekst dla modelu", True))
        first, second = self.records()
        self.assertEqual((first["status"], first["data"]["error"]["code"]), ("error", "not_found"))
        self.assertEqual((second["request_id"], second["tool"], second["status"], second["data"]["type"]), ("5", "danaco_t", "error", "error"))
        self.assertEqual([tool["name"] for tool in legacy.tools_list()], ["danaco_t"])
        self.assertNotIn("outputSchema", legacy.tools_list()[0])

    def test_no_record_when_activity_is_off_or_core_disabled(self):
        for env in ({"DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL": "off"}, {"DANACO_CODE_MCP_CORE_ENABLED": "0"}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env):
                self.result("danaco_read", {"file_path": "/a"})
                self.assertEqual(self.records(), [])

    def test_record_masks_credentials_and_clips_long_strings(self):
        spec = core.ToolSpec("danaco_read", lambda arg, ctx: core.ToolResult(data={"text": "Authorization: Bearer abcdefghijkl123", "big": "x" * 9000}),
                             "Odczyt", "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.", {}, [], {"readOnlyHint": True},
                             {"text": {"type": "string"}, "big": {"type": "string"}})
        server = core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": {}}}, sync=True)
        data = self.records()[0]["data"]
        self.assertIn("[ZAMASKOWANO]", data["text"])
        self.assertNotIn("abcdefghijkl123", data["text"])
        self.assertLess(len(data["big"]), 4100)

    def test_structured_output_enabled_restores_structured_content(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"}):
            result = self.result("danaco_read", {"file_path": "/a"})
        self.assertTrue(result["structuredContent"]["ok"])
        self.assertEqual(self.records()[0]["data"]["lines"], 2)


class VerbatimContentTests(ServerCase):
    """Lint sprawdza ramę dodaną przez narzędzie; treść dosłowna (strona, dokument, plik) jest pomijana."""

    DOCUMENT = "# Tytuł strony\n\nAkapit.\n\n## Sekcja\n\n- punkt\n---\nkoniec"

    def lint_events(self) -> list[dict]:
        path = self.root / "audit.jsonl"
        if not path.exists():
            return []
        return [e for e in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if e.get("event") == "lint"]

    def run_text(self, result: core.ToolResult) -> str:
        spec = core.ToolSpec("danaco_read", lambda arg, ctx: result, "Odczyt", "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.", {}, [],
                             {"readOnlyHint": True})
        server = core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": {}}}, sync=True)
        return core.strip_mark(self.out[-1]["result"]["content"][0]["text"])

    def test_document_headings_pass_but_tool_added_heading_is_rejected(self):
        self.assertEqual(core.lint_text(self.DOCUMENT, "text", [self.DOCUMENT]), [])
        self.assertTrue(core.lint_text(self.DOCUMENT), "bez oznaczenia treść dosłowna jest sprawdzana")
        framed = "# Nagłówek narzędzia\n" + self.DOCUMENT
        problems = core.lint_text(framed, "text", [self.DOCUMENT])
        self.assertIn("nagłówek Markdown", problems)
        self.assertEqual(core.lint_text("Sukces\n" + self.DOCUMENT, "text", self.DOCUMENT), ["fraza-wypełniacz"])

    def test_server_does_not_report_verbatim_content_but_reports_frame(self):
        self.assertEqual(self.run_text(core.ToolResult(text=self.DOCUMENT, verbatim=self.DOCUMENT)), self.DOCUMENT)
        self.assertEqual(self.lint_events(), [])
        text = self.run_text(core.ToolResult(text="# Wynik narzędzia\n" + self.DOCUMENT, verbatim=[self.DOCUMENT]))
        self.assertTrue(text.startswith("# Wynik narzędzia"))
        self.assertEqual(self.lint_events()[0]["violations"], ["nagłówek Markdown"])

    def test_verbatim_alone_becomes_the_text(self):
        self.assertEqual(self.run_text(core.ToolResult(verbatim=self.DOCUMENT)), self.DOCUMENT)
        self.assertEqual(self.lint_events(), [])

    def test_content_not_marked_verbatim_is_still_reported(self):
        self.run_text(core.ToolResult(text=self.DOCUMENT))
        self.assertIn("nagłówek Markdown", self.lint_events()[0]["violations"])

    def test_markdown_format_default_is_not_affected_for_documents(self):
        spec = core.ToolSpec("danaco_read", lambda arg, ctx: core.ToolResult(text=self.DOCUMENT, verbatim=self.DOCUMENT), "Odczyt",
                             "Czyta.\n\n# Instrukcje\n- Test.\n\nNIE należy.", {}, [], {"readOnlyHint": True})
        server = core.Server("s", "1", lambda: {"danaco_read": spec}, "i", area="FILES", emit=self.out.append)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_FORMAT": "markdown"}):
            server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "danaco_read", "arguments": {}}}, sync=True)
        self.assertEqual(core.strip_mark(self.out[-1]["result"]["content"][0]["text"]), self.DOCUMENT)
        self.assertEqual(self.lint_events(), [])


class ValidatorTests(unittest.TestCase):
    def test_check_against_schema_reports_missing_and_wrong_types(self):
        schema = {"type": "object", "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}}, "required": ["ok"]}
        self.assertEqual(core.check_against_schema({"ok": True, "n": 1}, schema), [])
        self.assertEqual(core.check_against_schema({}, schema), ["brak pola wymaganego ok"])
        self.assertEqual(core.check_against_schema({"ok": True, "n": True}, schema), ["pole n: zły typ bool"])


class DescriptionContractTests(unittest.TestCase):
    def test_polish_and_english_descriptions_follow_the_same_rules(self):
        self.assertEqual(core.description_problems("Czyta plik.\n\n# Instrukcje\n- Test.\n\nNIE należy czytać sekretów."), [])
        self.assertEqual(core.description_problems("Reads a file.\n\n# Instructions\n- Test.\n\nDo NOT read secrets."), [])
        self.assertEqual(core.description_language("Reads.\n\n# Instructions\n- Test."), "en")

    def test_description_without_a_section_a_prohibition_or_over_the_limit_is_reported(self):
        self.assertEqual(len(core.description_problems("Czyta plik.")), 1)
        self.assertEqual(len(core.description_problems("Reads.\n\n# Instructions\n- Test.")), 1)
        long = "Reads.\n\n# Instructions\n- " + "x" * core.DESCRIPTION_MAX_CHARS + "\n\nNEVER."
        self.assertEqual(len(core.description_problems(long)), 1)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
