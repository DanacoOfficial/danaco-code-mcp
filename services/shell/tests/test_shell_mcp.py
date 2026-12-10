# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_mcp.py
# Responsibility:   Testy programu Shell (narzędzia `Bash` i `Jobs`) na prawdziwym rdzeniu `mcp_core`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy programu Shell (narzędzia `Bash` i `Jobs`) na prawdziwym rdzeniu `mcp_core`.

Wywołania idą przez `Server.handle` (jak z `tools/call`); polecenia pierwszego planu działają w trwałej sesji bash, zadania w tle
w prawdziwych procesach w katalogu tymczasowym. Część testów uruchamia serwer Danaco (`mcp_server.py`) jako proces stdio.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from danaco_core import activity  # noqa: E402
from danaco_core import mcp_core as core  # noqa: E402
from danaco_shell import jobs as shell_jobs  # noqa: E402
from danaco_shell import tools as shell  # noqa: E402

SERVER_FILE = ROOT / "services" / "server" / "src" / "mcp_server.py"
#: Test używa serwera zagregowanego z wyłącznie programem Shell (zmienne grup wyłączają pozostałe programy monorepo).
ONLY_SHELL = {f"DANACO_CODE_MCP_{key}_ENABLED": "0" for key in
              ("FILES", "WEB", "TASKS", "SESSION", "AGENTS", "PROGRAMS", "VM", "CRON", "LSP", "GIT")}
DURATION = r"(<0\.1|\d+\.\d)s"
SHELL_ENDED = r"\[powłoka zakończyła pracę; [^\]]+\]"  # Uwaga dopisywana, gdy polecenie zakończyło proces powłoki sesji (exit, set -e, sygnał).
OWN_VARIABLES = ("DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_")
KEEP_VARIABLES = ("DANACO_CODE_MCP_CORE_RESULTS_DIR", "DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_CORE_CACHE_DIR",
                  "DANACO_CODE_MCP_SHELL_FOLLOW")  # Według conftest.py testy nie czekają wywołania na koniec zadania.
CLEANUP_SECONDS = 5.0
RUNNER_JOIN_SECONDS = 5.0
#: Python nadaje wątkowi bez nazwy nazwę `Thread-N (<funkcja>)`, więc wątek oczekujący na koniec zadania w tle ma ten przyrostek.
RUNNER_THREAD_SUFFIX = "(_await_runner)"


def remove_temporary_directory(directory: tempfile.TemporaryDirectory, seconds: float = CLEANUP_SECONDS) -> None:
    """Usuwa katalog tymczasowy testu i ponawia usuwanie przez najwyżej `seconds` sekund.

    Wątek kończącego się zadania w tle może dopisać plik wyniku w trakcie usuwania drzewa, co daje błąd `Directory not empty`;
    po upływie czasu funkcja zgłasza ostatni błąd.
    """
    deadline = time.monotonic() + seconds
    while True:
        try:
            directory.cleanup()
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def join_runner_threads(before: set[threading.Thread], seconds: float = RUNNER_JOIN_SECONDS) -> None:
    """Czeka najwyżej `seconds` sekund na koniec wątków zadań w tle uruchomionych w trakcie testu.

    Wątek `_await_runner` zapisuje wpis w dzienniku aktywności już po oznaczeniu zadania jako zakończonego. Bez oczekiwania wpis trafia
    do dziennika następnego testu, którego zadania mają te same numery (`job-1`, `job-2`), i podmienia jego wpisy.
    """
    deadline = time.monotonic() + seconds
    for thread in threading.enumerate():
        if thread not in before and thread.name.endswith(RUNNER_THREAD_SUFFIX):
            thread.join(max(0.0, deadline - time.monotonic()))


class ShellCase(unittest.TestCase):
    """Przygotowuje serwer próbny z emiterem do listy, osobnym katalogiem zadań oraz wynikami i dziennikiem w katalogu tymczasowym."""

    def setUp(self) -> None:
        self.threads_before = set(threading.enumerate())
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / "protected").mkdir()
        self.previous_cwd = os.getcwd()
        os.chdir(self.root)
        self.env = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "CLAUDE_CODE_SESSION_ID": "sess-shell", "DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "results"),
            "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"), "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache"),
            "DANACO_CODE_MCP_SHELL_JOBS_DIR": str(self.root / "jobs"), "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full",
            "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1",
            "DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(self.root / "protected"), "DANACO_SESSION": str(self.root / "session-dir")})
        self.env.start()
        for name in [n for n in os.environ if n.startswith(OWN_VARIABLES) and n not in KEEP_VARIABLES
                     and n not in ("DANACO_CODE_MCP_CORE_SCHEMA_LEVEL", "DANACO_CODE_MCP_SHELL_JOBS_DIR", "DANACO_CODE_MCP_FILES_PATHS_PROTECTED",
                                   "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT", "DANACO_CODE_MCP_SHELL_BASH")]:
            os.environ.pop(name)
        shell._MANAGERS.clear()
        self.out: list = []
        self.server = core.Server("danaco-shell-mcp", shell.VERSION, shell.tool_definitions, shell.INSTRUCTIONS, names=list(shell.tool_definitions()),
                                  area="SHELL", emit=self.out.append)

    def tearDown(self) -> None:
        for mgr in list(shell._MANAGERS.values()):
            for job in mgr.list_jobs():
                if not job.finished:
                    mgr.stop(job, "KILL", 0.2)
        for pool in list(shell._POOLS.values()):
            pool.close_all()
        join_runner_threads(self.threads_before)
        shell._POOLS.clear()
        shell._MANAGERS.clear()
        os.chdir(self.previous_cwd)
        self.env.stop()
        remove_temporary_directory(self.tmp)

    def call(self, name: str, arguments=None) -> dict:
        outputs: list = []
        server = core.Server("danaco-shell-mcp", shell.VERSION, lambda: shell.TOOLS, shell.INSTRUCTIONS, names=list(shell.TOOLS),
                             area="SHELL", emit=outputs.append)
        server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
                      sync=True)
        self.assertEqual(len(outputs), 1)
        return outputs[0]["result"]

    def run_shell(self, command: str, **arguments) -> dict:
        return self.call("Bash", dict(arguments, command=command))

    def job(self, **arguments) -> dict:
        return self.call("Jobs", arguments)

    def text(self, result: dict) -> str:
        return core.strip_mark(result["content"][0]["text"])

    def background(self, command: str, **arguments) -> str:
        result = self.run_shell(command, background=True, **arguments)
        self.assertRegex(self.text(result), r"^JOB job-\d+$")
        return result["structuredContent"]["jobId"]

    def finished_job_text(self, job_id: str, action: str = "output", seconds: float = 90) -> str:
        """Czeka na zakończenie zadania w tle: pojedyncze wywołanie Jobs czeka najwyżej 3 s, więc test odpytuje do chwili wyniku DONE albo FAIL."""
        deadline = time.monotonic() + seconds
        text = self.text(self.job(action=action, job_id=job_id, wait_s=3, until="exit"))
        while not text.startswith(("DONE ", "FAIL ")) and time.monotonic() < deadline:
            text = self.text(self.job(action=action, job_id=job_id, wait_s=3, until="exit"))
        return text

    def read_pid(self, name: str = "child.pid", seconds: float = 5) -> int:
        path = self.root / name
        end = time.time() + seconds
        while time.time() < end:
            if path.exists() and path.read_text().strip():
                return int(path.read_text().strip())
            time.sleep(0.05)
        raise AssertionError(f"brak pliku {name}")

    def wait_dead(self, pid: int, seconds: float = 5) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            if not shell_jobs.process_alive(pid):
                return True
            time.sleep(0.05)
        return False


def expected_tool_names() -> list[str]:
    """Zwraca narzędzia programu: Nurt tylko, gdy host ma program nurt, a PowerShell tylko, gdy host ma pwsh."""
    nurt = ["Nurt"] if shell.shell_nurt.nurt_binary() else []
    return nurt + ["Bash", "Jobs", "Monitor"] + (["PowerShell"] if shell.powershell_binary() else [])


def list_tools_from_process(environment: dict) -> list[dict]:
    """Zwraca `tools/list` z procesu serwera Danaco po stdio."""
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    done = subprocess.run([sys.executable, str(SERVER_FILE)], input="\n".join(json.dumps(m) for m in messages) + "\n",
                          capture_output=True, text=True, env=environment, timeout=60, check=False)
    replies = {json.loads(line)["id"]: json.loads(line) for line in done.stdout.splitlines()}
    return replies[2]["result"]["tools"]


class BashVisibilityTests(ShellCase):
    def test_bash_is_hidden_without_the_variable_and_powershell_follows_the_host(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_BASH": ""}):
            names = list(shell.tool_definitions())
        self.assertNotIn("Bash", names)
        self.assertEqual("PowerShell" in names, bool(shell.powershell_binary()))
        self.assertIn("Jobs", names)
        self.assertIn("Bash", shell.tool_definitions())


class DefinitionTests(ShellCase):
    def check_tool(self, tool: dict) -> None:
        """Sprawdza reguły opisu i schematu narzędzia: opis do 2000 znaków z sekcją instrukcji i zakazem, tytuł, adnotacje, pola opisane."""
        name = tool["name"]
        description = tool["description"]
        self.assertEqual(core.description_problems(description), [], name)
        self.assertLessEqual(len(description.split("\n", 1)[0]), 200, name)
        self.assertTrue(tool["title"], name)
        self.assertIn("readOnlyHint", tool["annotations"], name)
        schema = tool["inputSchema"]
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False, name)
        for field, definition in schema["properties"].items():
            self.assertTrue(definition.get("description"), f"{name}.{field}")
            if field not in schema.get("required", []):
                self.assertTrue(any(marker in definition["description"] for marker in core.DEFAULT_MARKERS), f"{name}.{field}")

    def test_tools_follow_contract_on_every_schema_level(self):
        for level in ("basic", "standard", "full"):
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": level}):
                tools = self.server.tools_list()
                self.assertEqual([t["name"] for t in tools], expected_tool_names())
                for tool in tools:
                    with self.subTest(level=level, tool=tool["name"]):
                        self.check_tool(tool)

    def test_fields_read_by_hooks_and_guards_keep_their_names_and_types(self):
        schema = {t["name"]: t["inputSchema"] for t in self.server.tools_list()}["Bash"]
        self.assertEqual(schema["required"], ["command"])
        for name, kind in (("command", "string"), ("background", "boolean"), ("timeout_s", "integer"), ("cwd", "string"),
                           ("stdin", "string"), ("description", "string")):
            self.assertEqual(schema["properties"][name]["type"], kind, name)
        self.assertNotIn("commands", schema["properties"])  # Tablica poleceń byłaby poza zasięgiem guardów (pole command).
        self.assertIs(schema["additionalProperties"], False)

    def test_schema_levels_hide_optional_features(self):
        def names(level, tool="Bash"):
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": level}):
                return set({t["name"]: t["inputSchema"] for t in self.server.tools_list()}[tool]["properties"])
        basic, standard, full = names("basic"), names("standard"), names("full")
        self.assertTrue({"command", "cwd", "timeout_s", "background", "stdin", "env", "max_output_chars", "tail", "merge_stderr",
                         "description", "verbosity"} <= basic)
        self.assertFalse({"output", "label", "max_mem_mb", "save_to"} & basic)
        self.assertTrue({"output", "output_filter", "filter_context", "dedupe_lines", "quiet_on_success", "label", "save_to"} <= standard)
        self.assertTrue({"max_mem_mb", "max_cpu_s", "nice"} <= standard)  # Limity działają także na pierwszym planie.
        self.assertFalse({"stdin_file"} & standard)
        self.assertTrue({"max_mem_mb", "max_cpu_s", "nice", "stdin_file", "note", "budget_tokens"} <= full)
        self.assertTrue({"wait_for", "until", "signal"} <= names("standard", "Jobs"))
        self.assertNotIn("older_than_s", names("standard", "Jobs"))

    def test_real_process_lists_the_program_tools(self):
        environment = dict(os.environ, DANACO_CODE_MCP_CORE_SCHEMA_LEVEL="full", **ONLY_SHELL)
        listed = list_tools_from_process(environment)
        # Lista płaska zaczyna się od pozycji grup (`Danaco<Grupa>`, moduł `groups`); program powłoki daje pozycję DanacoShell.
        self.assertEqual([t["name"] for t in listed if t["name"].startswith("Danaco")], ["DanacoShell"])
        tools = [t for t in listed if not t["name"].startswith("Danaco")]
        self.assertEqual([t["name"] for t in tools], expected_tool_names())
        for tool in tools:
            self.check_tool(tool)

    def test_descriptions_stay_within_limits_and_name_the_companion_tools(self):
        by_name = {t["name"]: t for t in self.server.tools_list()}
        self.assertIn("Jobs", by_name["Bash"]["description"])
        self.assertIn("Bash", by_name["Jobs"]["description"])
        for tool in by_name.values():
            self.assertLessEqual(len(tool["description"]), core.DESCRIPTION_MAX_CHARS)

    def test_program_declaration_names_the_shell_program(self):
        from danaco_shell import program as shell_program  # noqa: PLC0415
        info = shell_program.program()
        self.assertEqual(info.key, "shell")
        self.assertIs(info.server, shell.SERVER)


class ForegroundTests(ShellCase):
    def test_success_returns_clean_output_and_structured_content(self):
        result = self.run_shell("printf 'a\\nb\\n'")
        self.assertEqual(self.text(result), "a\nb")
        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        self.assertTrue(data["ok"])
        self.assertEqual(data["exitCode"], 0)
        self.assertIs(data["timedOut"], False)
        self.assertIs(data["truncated"], False)
        self.assertEqual(data["jobId"], "job-1")
        self.assertEqual(data["cwd"], str(self.root))
        self.assertEqual(Path(data["stdoutPath"]).read_text(), "a\nb\n")
        self.assertTrue(Path(data["stderrPath"]).exists())
        self.assertNotIn("signal", data)
        self.assertIsInstance(data["durationMs"], int)
        self.assertEqual(data["outputLines"], 2)
        self.assertEqual(core.check_against_schema(data, shell.TOOLS["Bash"].output_schema()), [])

    def test_default_response_carries_text_only(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "0"}):
            result = self.run_shell("printf 'a\\nb\\n'")
            failed = self.run_shell("exit 3")
        self.assertNotIn("structuredContent", result)
        self.assertEqual(self.text(result), "a\nb")
        self.assertNotIn("structuredContent", failed)
        self.assertTrue(failed["isError"])
        self.assertRegex(self.text(failed), rf"^EXIT 3 {DURATION}\n{SHELL_ENDED}$")

    def test_command_output_is_verbatim_for_the_linter(self):
        heading = "printf '# Nagłówek polecenia\\n=====\\n'"
        verbatim = "# Nagłówek polecenia\n====="
        self.assertNotEqual(core.lint_text(verbatim, "text"), [])  # Bez verbatim linter zgłasza nagłówek i linię ozdobną.
        for fmt in ("text", "compact"):
            for command in (heading, heading + "; exit 2"):
                result = self.run_shell(command, format=fmt)
                with self.subTest(fmt=fmt, command=command):
                    self.assertIn(verbatim, self.text(result))
                    self.assertEqual(core.lint_text(self.text(result), fmt, [verbatim]), [])
        audit = self.root / "audit.jsonl"
        self.assertNotIn('"lint"', audit.read_text() if audit.exists() else "")  # Rdzeń nie zgłosił naruszenia.

    def test_job_output_is_verbatim_for_the_linter(self):
        job_id = self.background("printf '# Nagłówek zadania\\n'")
        text = self.text(self.job(action="output", job_id=job_id, wait_s=10, until="exit"))
        self.assertIn("# Nagłówek zadania", text)
        audit = self.root / "audit.jsonl"
        self.assertNotIn('lint', audit.read_text() if audit.exists() else "")

    def test_output_files_are_private(self):
        data = self.run_shell("echo x")["structuredContent"]
        for key in ("stdoutPath", "stderrPath"):
            self.assertEqual(os.stat(data[key]).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(os.path.dirname(data["stdoutPath"])).st_mode & 0o777, 0o700)

    def test_nonzero_exit_signal_and_timeout_status_lines(self):
        failed = self.run_shell("echo przed; exit 3")
        self.assertRegex(self.text(failed), rf"^EXIT 3 {DURATION}\n{SHELL_ENDED}\nprzed$")
        self.assertEqual(failed["structuredContent"]["exitCode"], 3)
        self.assertEqual((failed["structuredContent"]["activity"]["status"], failed["structuredContent"]["activity"]["exit_code"]),
                         ("exited", 3))
        self.assertTrue(failed["isError"])
        self.assertIs(failed["structuredContent"]["ok"], False)
        self.assertEqual(failed["structuredContent"]["jobId"], "job-1")  # Dane zostają mimo isError.
        self.assertFalse(self.run_shell("true")["isError"])
        killed = self.run_shell("kill -9 $$")
        self.assertTrue(killed["isError"])
        self.assertRegex(self.text(killed), rf"^SIG KILL {DURATION}\n{SHELL_ENDED}$")
        self.assertEqual(killed["structuredContent"]["signal"], "KILL")
        self.assertEqual(killed["structuredContent"]["exitCode"], 137)
        started = time.time()
        timeout = self.run_shell("perl -e 'select(undef,undef,undef,30)'")  # Reguła trzech sekund: pierwszy plan nie zabija polecenia, tylko przechodzi w tło po 3 s.
        self.assertRegex(self.text(timeout), r"^BG job-\d+ po 3s\n")
        self.assertFalse(timeout["isError"])
        self.assertIs(timeout["structuredContent"]["timedOut"], False)
        self.assertNotIn("exitCode", timeout["structuredContent"])
        self.assertEqual(timeout["structuredContent"]["activity"]["status"], "running")
        self.assertLess(time.time() - started, 15)

    def test_timeout_has_no_default_and_maximum_comes_from_variable(self):
        # Reguła trzech sekund: zmienna TIMEOUT_DEFAULT_S została usunięta (jest ignorowana), a bez timeout_s zadanie w tle nie ma limitu.
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_TIMEOUT_DEFAULT_S": "1"}):
            unlimited = self.run_shell("perl -e 'select(undef,undef,undef,30)'")
            self.assertRegex(self.text(unlimited), r"^BG job-\d+ po 3s\n")
            self.assertNotIn("Limit całego zadania", self.text(unlimited))
            job_id = unlimited["structuredContent"]["jobId"]
            self.assertEqual(shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / job_id / "meta.json"))["timeout_s"], 0)
            self.assertRegex(self.text(self.job(action="status", job_id=job_id)), rf"^RUN {job_id} ")  # Zmienna z limitem nie zatrzymuje zadania.
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_TIMEOUT_MAX_S": "5"}):
            refused = self.run_shell("true", timeout_s=10)
            self.assertTrue(refused["isError"])
            self.assertRegex(self.text(refused), r"^ERR invalid_argument: ")
        self.assertEqual(self.text(self.run_shell("echo ok", timeout_s=86400)), "ok")
        self.assertIn("86400", json.dumps(shell.TOOLS["Bash"].definition()))

    def test_timeout_keeps_the_process_group_alive_until_the_job_is_stopped(self):
        # Reguła trzech sekund: przejście w tło po 3 s nie zabija procesów; kończy je dopiero Jobs action=stop (polecenie `wait` jest zakazane na pierwszym planie).
        result = self.run_shell("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; perl -e 'select(undef,undef,undef,300)'")
        self.assertRegex(self.text(result), r"^BG job-\d+ po 3s\n")
        job_id = result["structuredContent"]["jobId"]
        child = self.read_pid()
        self.assertTrue(shell_jobs.process_alive(child), "proces potomny nie powinien zginąć po przejściu w tło")
        self.job(action="stop", job_id=job_id, grace_s=3)
        self.assertTrue(self.wait_dead(child), "proces potomny przeżył stop zadania")

    def test_ansi_carriage_returns_and_repeats_are_cleaned_in_text_but_not_in_files(self):
        command = "printf '\\033[31mczerwony\\033[0m\\nx\\nx\\nx\\npasek 10%%\\rpasek 100%%\\n'"
        result = self.run_shell(command)
        self.assertEqual(self.text(result), "czerwony\nx (×3)\npasek 100%")
        raw = Path(result["structuredContent"]["stdoutPath"]).read_bytes()
        self.assertIn(b"\x1b[31m", raw)
        self.assertIn(b"\r", raw)
        self.assertEqual(self.text(self.run_shell("printf 'x\\nx\\n'", dedupe_lines=False)), "x\nx")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_COLLAPSE_REPEATS": "0"}):
            self.assertEqual(self.text(self.run_shell("printf 'x\\nx\\n'")), "x\nx")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_COLLAPSE_CR": "0"}):
            self.assertIn("\r", self.text(self.run_shell("printf 'pasek 10%%\\rpasek 100%%\\n'")))

    def test_truncation_keeps_head_and_tail_with_one_marker_and_full_output_in_files(self):
        result = self.run_shell("seq 1 5000", max_output_chars=600)
        lines = self.text(result).split("\n")
        markers = [x for x in lines if x.startswith("…[+")]
        self.assertEqual(len(markers), 1)
        self.assertEqual(lines[0], "1")
        self.assertEqual(lines[-1], "5000")
        self.assertLess(lines.index(markers[0]), len(lines) - 1)
        self.assertIn(result["structuredContent"]["stdoutPath"], markers[0])
        self.assertIs(result["structuredContent"]["truncated"], True)
        self.assertEqual(len(Path(result["structuredContent"]["stdoutPath"]).read_text().splitlines()), 5000)
        head, tail = lines[: lines.index(markers[0])], lines[lines.index(markers[0]) + 1:]
        self.assertLessEqual(len("\n".join(head + tail)), 600)
        self.assertLess(len("\n".join(head)), len("\n".join(tail)))  # Głowa zajmuje 3/8 limitu, a ogon 5/8.

    def test_default_output_limit_comes_from_variable(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_OUTPUT_MAX_CHARS": "300"}):
            lines = self.text(self.run_shell("seq 1 5000")).split("\n")
        self.assertLessEqual(len("\n".join(x for x in lines if not x.startswith("…[+"))), 300)
        self.assertEqual(len([x for x in lines if x.startswith("…[+")]), 1)

    def test_output_modes(self):
        command = "echo koniec-pierwszy; echo 'Error: zepsute' >&2; echo drugi"
        self.assertEqual(self.text(self.run_shell(command, output="stderr")), "Error: zepsute")
        self.assertEqual(self.text(self.run_shell(command, output="errors")), "Error: zepsute")
        self.assertRegex(self.text(self.run_shell(command, output="none")), rf"^OK {DURATION} 3L$")
        self.assertEqual(self.text(self.run_shell(command)), "koniec-pierwszy\ndrugi\nError: zepsute")
        tail = self.text(self.run_shell("seq 1 3000", tail=True, max_output_chars=200))
        self.assertTrue(tail.startswith("…[+"))
        self.assertEqual(tail.split("\n")[-1], "3000")
        summary = self.text(self.run_shell("seq 1 50; echo Error: x", output="summary"))
        self.assertEqual(summary.split("\n")[-1], "Error: x")
        self.assertEqual(len(summary.split("\n")), 8)

    def test_summary_failure_reports_error_line_count(self):
        result = self.run_shell("echo Error: a; echo fatal: b; exit 2", output="summary")
        self.assertRegex(self.text(result).split("\n")[0], rf"^EXIT 2 {DURATION} errors=2$")
        self.assertEqual(result["structuredContent"]["errorLines"], 2)

    def test_filter_returns_matching_lines_only(self):
        result = self.run_shell("printf 'a\\nWAZNE 1\\nb\\nc\\nWAZNE 2\\n'", output_filter="WAZNE")
        self.assertEqual(self.text(result), "WAZNE 1\nWAZNE 2")
        self.assertEqual(self.text(self.run_shell("printf 'a\\nWAZNE\\nb\\n'", output_filter="WAZNE", filter_context=1)), "a\nWAZNE\nb")
        bad = self.run_shell("true", output_filter="(")
        self.assertRegex(self.text(bad), r"^ERR invalid_argument: ")

    def test_quiet_success_and_quiet_verbosity_confirmations(self):
        self.assertRegex(self.text(self.run_shell("echo a; echo b", quiet_on_success=True)), rf"^OK {DURATION} 2L$")
        self.assertRegex(self.text(self.run_shell("echo a; echo b", verbosity="quiet")), rf"^OK {DURATION} 2L$")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_QUIET_ON_SUCCESS": "1"}):
            self.assertRegex(self.text(self.run_shell("echo a")), rf"^OK {DURATION} 1L$")
        self.assertRegex(self.text(self.run_shell("true")), rf"^OK {DURATION} 0L$")  # Polecenie kończy się sukcesem bez wyjścia.
        failed = self.text(self.run_shell("echo wyjście; exit 4", verbosity="quiet"))
        self.assertRegex(failed, rf"^EXIT 4 {DURATION}\n{SHELL_ENDED}\nwyjście$")
        self.assertRegex(self.text(self.run_shell("echo wyjście; exit 4", quiet_on_success=True)), r"^EXIT 4 ")

    def test_merge_stderr_keeps_event_order(self):
        command = "echo a; echo b >&2; echo c"
        self.assertEqual(self.text(self.run_shell(command)), "a\nc\nb")
        merged = self.run_shell(command, merge_stderr=True)
        self.assertEqual(self.text(merged), "a\nb\nc")
        self.assertEqual(merged["structuredContent"]["stdoutPath"], merged["structuredContent"]["stderrPath"])

    def test_stdin_text_and_stdin_file(self):
        self.assertEqual(self.text(self.run_shell("cat", stdin="z pola stdin\n")), "z pola stdin")
        (self.root / "input.txt").write_text("z pliku\n")
        self.assertEqual(self.text(self.run_shell("cat", stdin_file=str(self.root / "input.txt"))), "z pliku")
        (self.root / "protected" / "key.txt").write_text("tajne")
        refused = self.run_shell("cat", stdin_file=str(self.root / "protected" / "key.txt"))
        self.assertTrue(refused["isError"])
        self.assertRegex(self.text(refused), r"^ERR protected_path: ")
        self.assertNotIn("tajne", json.dumps(refused))
        self.assertRegex(self.text(self.run_shell("cat", stdin_file=str(self.root / "missing.txt"))), r"^ERR not_found: ")

    def limited_output(self, command: str, **arguments) -> str:
        """Wyjście polecenia w tle (limity zasobów obowiązują zadania w tle, nie trwałą powłokę pierwszego planu)."""
        job_id = self.background(command, **arguments)
        text = self.text(self.job(action="output", job_id=job_id, wait_s=15, until="exit"))
        return text.split("\n", 1)[1] if "\n" in text else ""

    def test_limits_are_applied_through_resource_limits(self):
        self.assertEqual(self.limited_output("ulimit -t", max_cpu_s=9), "9")
        self.assertEqual(self.limited_output("ulimit -v", max_mem_mb=2048), str(2048 * 1024))
        self.assertEqual(self.limited_output("nice", nice=6), "6")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_LIMIT_CPU_S": "11"}):
            self.assertEqual(self.limited_output("ulimit -t"), "11")

    def test_limit_variables_are_ceilings_for_call_fields(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_LIMIT_CPU_S": "11", "DANACO_CODE_MCP_SHELL_LIMIT_MEM_MB": "1024"}):
            self.assertEqual(self.limited_output("ulimit -t", max_cpu_s=500000), "11")
            self.assertEqual(self.limited_output("ulimit -t", max_cpu_s=5), "5")
            self.assertEqual(self.limited_output("ulimit -v", max_mem_mb=999999), str(1024 * 1024))
            self.assertEqual(self.limited_output("ulimit -v", max_mem_mb=512), str(512 * 1024))
        self.assertEqual(shell.capped_limit(0, "DANACO_CODE_MCP_SHELL_LIMIT_CPU_S"), 0)
        self.assertEqual(shell.capped_limit(7, "DANACO_CODE_MCP_SHELL_LIMIT_CPU_S"), 7)

    def test_runner_failure_reason_reaches_text_and_data(self):
        # Zmiana celowa: pierwszy plan działa w trwałej powłoce bez runnera, więc interpreter runnera go nie dotyczy (tło: osobny test).
        shell.manager().python = str(self.root / "no-python")
        result = self.run_shell("true")
        self.assertRegex(self.text(result), rf"^OK {DURATION} 0L$")
        self.assertNotIn("runnerError", result["structuredContent"])
        job_id = self.background("true")
        self.assertRegex(self.text(self.job(action="status", job_id=job_id)), rf"^FAIL {job_id} 127 ")

    def test_lost_job_is_reported_as_lost_not_as_exit_none(self):
        job = shell.shell_jobs.Job(job_id="job-1", directory=str(self.root), session="s", command="x", cwd="/", lost=True,
                                   started=time.time())
        self.assertRegex(shell.failure_line(job), rf"^LOST {DURATION}$")
        self.assertEqual(shell.failure_digest(job, {}), "Proces nadzorujący zniknął bez wyniku")
        job.result, job.lost = {"exitCode": 127, "runnerError": "FileNotFoundError: brak"}, False
        self.assertRegex(shell.failure_line(job), rf"^EXIT 127 {DURATION} runner: FileNotFoundError: brak$")

    def test_usage_is_reported_in_data_not_in_text(self):
        # Zmiana celowa: trwała powłoka pierwszego planu nie mierzy zużycia zasobów; raportuje je runner zadań w tle.
        self.assertNotIn("usage", self.run_shell("echo x")["structuredContent"])
        job_id = self.background("echo x")
        status = self.job(action="status", job_id=job_id, wait_s=10)
        self.assertGreater(status["structuredContent"]["usage"]["maxrss_kb"], 0)
        self.assertNotIn("maxrss", self.text(status))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_USAGE": "0"}):
            self.assertNotIn("usage", self.run_shell("echo x")["structuredContent"])

    def test_command_is_not_echoed_in_text_or_data(self):
        marker = "KOMENTARZ_Z_UNIKALNYM_TEKSTEM_12345"
        result = self.run_shell(f"true # {marker}")
        self.assertNotIn(marker, self.text(result))
        self.assertNotIn(marker, json.dumps({k: v for k, v in result["structuredContent"].items() if k != "activity"}))
        for key in ("command", "stdin", "url"):
            self.assertNotIn(key, result["structuredContent"])

    def test_missing_or_unknown_arguments_are_rejected(self):
        for arguments in ({}, {"command": ""}, {"command": "true", "commands": ["a", "b"]}, {"command": "true", "unknown": 1},
                          {"command": "true", "timeout_s": 0}, {"command": "a\x00b"}):
            result = self.call("Bash", arguments)
            with self.subTest(arguments=arguments):
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), r"^ERR invalid_argument: ")

    def test_save_to_writes_the_full_output_to_the_results_directory(self):
        result = self.run_shell("seq 1 2000", save_to="seq.txt")
        data = result["structuredContent"]
        saved = Path(data["saved_to"])
        self.assertTrue(saved.is_file())
        self.assertEqual(len(saved.read_text().splitlines()[1:]), 2000)
        self.assertRegex(self.text(result), r"^OK .+ \d+B")

    def test_parallel_calls_get_distinct_jobs(self):
        ids, texts = [], []

        def run(index):
            result = self.run_shell(f"echo {index}")
            ids.append(result["structuredContent"].get("jobId", f"error: {self.text(result)}"))
            texts.append(self.text(result))

        for _ in range(8):
            ids.clear()
            texts.clear()
            threads = [threading.Thread(target=run, args=(i,)) for i in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(sorted(texts), [str(i) for i in range(6)], ids)
            self.assertEqual(len(set(ids)), 6, ids)

    def test_text_passes_the_clean_output_lint_in_every_mode(self):
        scenarios = (("echo a; echo b", {}), ("exit 2", {}), ("echo x >&2; exit 1", {}), ("seq 1 3000", {"max_output_chars": 500}),
                     ("perl -e 'select(undef,undef,undef,30)'", {"timeout_s": 100}), ("true", {}), ("kill -9 $$", {}))
        for command, extra in scenarios:
            for fmt in ("text", "compact"):
                for verbosity in ("normal", "quiet"):
                    result = self.run_shell(command, format=fmt, verbosity=verbosity, **extra)
                    with self.subTest(command=command, fmt=fmt, verbosity=verbosity):
                        self.assertEqual(core.lint_text(self.text(result), fmt), [])
                        self.assertEqual(core.check_against_schema(result["structuredContent"], shell.TOOLS["Bash"].output_schema()), [])

    def test_activity_event_has_digest_and_detail_for_failures(self):
        ok = self.run_shell("echo a; echo b")["structuredContent"]["activity"]
        self.assertEqual((ok["tool"], ok["kind"], ok["status"]), ("Bash", "exec", "ok"))
        self.assertEqual(ok["digest"], "Kod 0, 2 wiersze wyjścia")
        bad = self.run_shell("echo Error: a; echo przyczyna >&2; exit 2")["structuredContent"]["activity"]
        self.assertEqual((bad["status"], bad["exit_code"]), ("exited", 2))
        self.assertEqual(bad["digest"], "Kod 2, 2 wiersze wyjścia")
        self.assertTrue(any("przyczyna" in line for line in bad["detail"]))
        events = [e for e in activity.iter_events("sess-shell") if e["tool"] == "Bash"]
        self.assertEqual(len(events), 2)


class DirectoryAndEnvironmentTests(ShellCase):
    def test_cd_is_remembered_between_calls_and_reported(self):
        (self.root / "subdir").mkdir()
        first = self.run_shell("cd subdir && pwd")
        self.assertEqual(self.text(first), str(self.root / "subdir"))
        self.assertEqual(first["structuredContent"]["cwd"], str(self.root / "subdir"))
        second = self.run_shell("pwd")
        self.assertEqual(self.text(second), str(self.root / "subdir"))
        self.assertEqual(second["structuredContent"]["cwd"], str(self.root / "subdir"))
        third = self.run_shell("cd .. && pwd")
        self.assertEqual(self.text(third), str(self.root))
        self.assertEqual(self.text(self.run_shell("pwd")), str(self.root))

    def test_explicit_cwd_applies_to_one_call_only(self):
        (self.root / "other").mkdir()
        self.assertEqual(self.text(self.run_shell("pwd", cwd=str(self.root / "other"))), str(self.root / "other"))
        self.assertEqual(self.text(self.run_shell("pwd")), str(self.root))
        self.assertEqual(self.text(self.run_shell("pwd", cwd="other")), str(self.root / "other"))  # Katalog względny liczy się od zapamiętanego.
        missing = self.run_shell("pwd", cwd=str(self.root / "nope"))
        self.assertRegex(self.text(missing), r"^ERR not_found: ")

    def test_protected_cwd_is_refused_and_never_remembered(self):
        refused = self.run_shell("pwd", cwd=str(self.root / "protected"))
        self.assertTrue(refused["isError"])
        self.assertRegex(self.text(refused), r"^ERR protected_path: ")
        result = self.run_shell(f"cd {self.root}/protected && pwd")
        self.assertEqual(self.text(self.run_shell("pwd")), str(self.root))  # Katalog chroniony nie został zapamiętany.
        self.assertEqual(result["structuredContent"]["cwd"], str(self.root))

    def test_child_environment_is_system_set_plus_explicit_session_and_tmpdir(self):
        session = "0cb4e711-d224-4e94-a50f-0c4e1efbf6a1"
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "tajny", "DANACO_CODE_MCP_SHELL_JOBS_MAX": "5", "CLAUDE_CODE_SESSION_ID": session,
                                          "MY_OTHER": "nie", "DANACO_PASSWORD": "tajne"}):
            os.environ.pop("DANACO_CODE_CLI_SESSION_ID", None)  # Identyfikator sesji uruchamiającej testy nie może przesłonić wartości testu.
            names = dict(line.split("=", 1) for line in self.text(self.run_shell("env")).splitlines() if "=" in line)
        self.assertEqual(names["DANACO_SESSION"], str(self.root / "session-dir"))
        self.assertEqual(names["TMPDIR"], str(self.root))
        self.assertEqual(names["DANACO_CODE_CLI_SESSION_ID"], session)
        self.assertIn("PATH", names)
        self.assertFalse({"GITHUB_TOKEN", "DANACO_CODE_MCP_SHELL_JOBS_MAX", "CLAUDE_CODE_SESSION_ID", "MY_OTHER", "DANACO_PASSWORD",
                          "DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_SHELL_ENABLED"} & set(names))
        self.assertEqual([n for n in names if n.startswith(("DANACO_CODE_CLI_", "DANACO_"))
                          and n not in ("DANACO_SESSION", "DANACO_CODE_CLI_SESSION_ID", "DANACO_CODE_MCP_SHELL_JOB_PROGRESS")], [])

    def test_session_id_variable_comes_from_the_server_environment_and_is_validated(self):
        uuid_a, uuid_b = "0cb4e711-d224-4e94-a50f-0c4e1efbf6a1", "5a1c9e20-7b34-4c8d-9e11-2f4a6b8c0d12"
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": uuid_a, "DANACO_CODE_CLI_SESSION_ID": uuid_b}):
            self.assertEqual(shell.child_environment()["DANACO_CODE_CLI_SESSION_ID"], uuid_b)  # Jawna zmienna ma pierwszeństwo.
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": uuid_a.upper()}):
            os.environ.pop("DANACO_CODE_CLI_SESSION_ID", None)
            self.assertEqual(shell.child_environment()["DANACO_CODE_CLI_SESSION_ID"], uuid_a)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "sess-shell", "DANACO_CODE_CLI_SESSION_ID": "../../x"}):
            self.assertNotIn("DANACO_CODE_CLI_SESSION_ID", shell.child_environment())  # Nie-UUID nie przechodzi do poleceń.

    def test_env_field_accepts_only_listed_names_and_refuses_credentials(self):
        refused = self.run_shell("true", env={"FREE_NAME": "x"})
        self.assertRegex(self.text(refused), r"^ERR invalid_argument: .*FREE_NAME.*DANACO_CODE_MCP_SHELL_ENV_ALLOWED")
        self.assertEqual(self.text(self.run_shell('printf %s "$DANACO_SESSION"', env={"DANACO_SESSION": "nadpisane"})), "nadpisane")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_ENV_ALLOWED": "MY_VAR,MY_API_KEY,MY_TOKEN"}):
            self.assertEqual(self.text(self.run_shell('printf %s "$MY_VAR"', env={"MY_VAR": "wartość"})), "wartość")
            for name in ("MY_API_KEY", "MY_TOKEN", "AUTH_X", "DANACO_PASSWORD"):
                result = self.run_shell("true", env={name: "x"})
                with self.subTest(name=name):
                    self.assertTrue(result["isError"])
                    self.assertRegex(self.text(result), r"^ERR invalid_argument: ")
            self.assertRegex(self.text(self.run_shell("true", env={"bad name": "x"})), r"^ERR invalid_argument: ")
            self.assertRegex(self.text(self.run_shell("true", env={"MY_VAR": 5})), r"^ERR invalid_argument: ")

    def test_allowed_names_are_passed_through_from_the_server_environment(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_ENV_ALLOWED": "PASS_ME,LEAK_TOKEN", "PASS_ME": "przeszło", "LEAK_TOKEN": "tajne"}):
            result = self.run_shell('printf "%s|%s" "$PASS_ME" "$LEAK_TOKEN"')
        self.assertEqual(self.text(result), "przeszło|")

    def test_foreground_can_be_disabled_for_continuous_work(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_FOREGROUND": "0"}):
            refused = self.run_shell("echo a")
            self.assertTrue(refused["isError"])
            self.assertRegex(self.text(refused), r"^ERR disabled: .*\nhint: .*background=true")
            self.assertRegex(self.text(self.run_shell("echo a", background=True)), r"^JOB job-\d+$")

    def test_area_head_variable_disables_the_server(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_ENABLED": "0"}):
            self.assertRegex(self.text(self.run_shell("echo a")), r"^ERR disabled: ")
            self.assertRegex(self.text(self.job(action="list")), r"^ERR disabled: ")

    def test_account_filter_refuses_tool_outside_the_list(self):
        filter_on = {"DANACO_CODE_MCP_SHELL_TOOLS_FILTER_ENABLED": "1", "DANACO_CODE_MCP_SHELL_TOOLS_ALLOWED": "Jobs"}
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_TOOLS_ALLOWED": "Jobs"}):
            self.assertEqual(self.text(self.run_shell("echo a")), "a")  # Bez przełącznika grupy filtr nie działa.
        with mock.patch.dict(os.environ, filter_on):
            self.assertRegex(self.text(self.run_shell("echo a")), r"^ERR disabled: ")
            self.assertEqual(self.text(self.job(action="list")), "0")


class BackgroundJobTests(ShellCase):
    def test_background_returns_immediately_with_job_id_and_paths(self):
        started = time.time()
        result = self.run_shell("perl -e 'select(undef,undef,undef,30)'", background=True, description="długie czekanie")
        self.assertLess(time.time() - started, 3)
        self.assertEqual(self.text(result), "JOB job-1")
        data = result["structuredContent"]
        self.assertEqual((data["jobId"], data["state"]), ("job-1", "running"))
        self.assertTrue(Path(data["stdoutPath"]).exists())
        self.assertEqual(result["structuredContent"]["activity"]["status"], "running")
        self.assertEqual(self.text(self.run_shell("perl -e 'select(undef,undef,undef,30)'", background=True, verbosity="quiet")), "JOB job-2")

    def test_background_has_no_default_limit_but_honours_explicit_timeout(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,30)'")
        meta = shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / job_id / "meta.json"))
        self.assertEqual(meta["timeout_s"], 0)
        limited = self.background("perl -e 'select(undef,undef,undef,30)'", timeout_s=1)
        status = self.job(action="status", job_id=limited, wait_s=15)
        self.assertRegex(self.text(status), rf"^FAIL {limited} 124 \d+s$")
        self.assertIs(status["structuredContent"]["timedOut"], True)

    def test_status_row_follows_the_grammar(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,30)'")
        row = self.text(self.job(action="status", job_id=job_id))
        self.assertRegex(row, rf"^RUN {job_id} - \d+s$")
        done = self.background("true")
        self.assertRegex(self.text(self.job(action="status", job_id=done, wait_s=10)), rf"^DONE {done} 0 \d+s$")
        failed = self.background("exit 5")
        self.assertRegex(self.text(self.job(action="status", job_id=failed, wait_s=10)), rf"^FAIL {failed} 5 \d+s$")

    def test_status_without_job_id_uses_the_latest_background_job(self):
        self.background("perl -e 'select(undef,undef,undef,30)'")
        second = self.background("perl -e 'select(undef,undef,undef,30)'")
        self.assertIn(second, self.text(self.job(action="status")))
        self.assertRegex(self.text(self.job(action="status", job_id="job-99")), r"^ERR not_found: ")

    def test_no_background_jobs_gives_not_found_hint(self):
        result = self.job(action="status")
        self.assertRegex(self.text(result), r"^ERR not_found: .*\nhint: .*background=true")

    def test_action_is_required_and_validated(self):
        self.assertRegex(self.text(self.job()), r"^ERR invalid_argument: ")
        self.assertRegex(self.text(self.job(action="explode")), r"^ERR invalid_argument: ")
        self.assertRegex(self.text(self.job(action="stop")), r"^ERR invalid_argument: ")

    def test_wait_s_waits_for_exit_and_respects_the_ceiling(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,0.6)'; echo gotowe")
        started = time.time()
        row = self.text(self.job(action="status", job_id=job_id, wait_s=20))
        self.assertRegex(row, rf"^DONE {job_id} 0 ")
        self.assertLess(time.time() - started, 10)
        slow = self.background("perl -e 'select(undef,undef,undef,30)'")
        started = time.time()  # Reguła trzech sekund: wait_s ponad 3 jest ucinane do 3 s (bez zmiennej).
        self.assertRegex(self.text(self.job(action="status", job_id=slow, wait_s=100)), rf"^RUN {slow} ")
        self.assertGreaterEqual(time.time() - started, 2.9)
        self.assertLess(time.time() - started, 6)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S": "1"}):  # Zmienna może sufit tylko skrócić.
            started = time.time()
            self.assertRegex(self.text(self.job(action="status", job_id=slow, wait_s=100)), rf"^RUN {slow} ")
            self.assertLess(time.time() - started, 6)

    def test_output_is_incremental_through_cursor(self):
        job_id = self.background("echo one; perl -e 'select(undef,undef,undef,0.5)'; echo two; perl -e 'select(undef,undef,undef,0.5)'; echo three; perl -e 'select(undef,undef,undef,30)'")
        first = self.job(action="output", job_id=job_id, wait_s=10, wait_for="two")
        self.assertEqual(self.text(first), "two")
        cursor = first["structuredContent"]["next_cursor"]
        self.assertRegex(cursor, r"^\d+\.\d+$")
        second = self.job(action="output", job_id=job_id, cursor=cursor, wait_s=10, wait_for="three")
        self.assertEqual(self.text(second), "three")
        third = self.job(action="output", job_id=job_id, cursor=second["structuredContent"]["next_cursor"])
        self.assertRegex(self.text(third), rf"^RUN {job_id} - \d+s$")  # Przy braku nowego wyjścia wynik zawiera sam wiersz stanu.
        everything = self.job(action="output", job_id=job_id)
        self.assertEqual(self.text(everything), "one\ntwo\nthree")

    def test_output_wait_returns_on_new_output_and_keeps_partial_lines_back(self):
        job_id = self.background("printf 'pół'; perl -e 'select(undef,undef,undef,0.6)'; printf ' wiersza\\n'; perl -e 'select(undef,undef,undef,30)'")
        result = self.job(action="output", job_id=job_id, wait_s=10)
        self.assertEqual(self.text(result), "pół wiersza")

    def test_finished_job_output_starts_with_the_status_row(self):
        job_id = self.background("echo a; echo b >&2; exit 2")
        self.job(action="status", job_id=job_id, wait_s=10)
        result = self.job(action="output", job_id=job_id)
        self.assertRegex(self.text(result), rf"^FAIL {job_id} 2 \d+s\na\nb$")
        self.assertEqual(self.text(self.job(action="output", job_id=job_id, output="stderr")).split("\n")[1:], ["b"])

    def test_output_modes_filter_and_since(self):
        job_id = self.background("seq 1 40; echo Error: x")
        self.job(action="status", job_id=job_id, wait_s=10)
        self.assertEqual(self.text(self.job(action="output", job_id=job_id, output_filter="Error")).split("\n")[1:], ["Error: x"])
        self.assertEqual(self.text(self.job(action="output", job_id=job_id, output="none")).split("\n"), [self.text(self.job(action="status", job_id=job_id))])
        summary = self.text(self.job(action="output", job_id=job_id, output="summary"))
        self.assertRegex(summary.split("\n")[0], r"errors=1$")
        self.assertEqual(summary.split("\n")[-1], "Error: x")
        skipped = self.text(self.job(action="output", job_id=job_id, since=len("".join(f"{i}\n" for i in range(1, 38)))))
        self.assertEqual(skipped.split("\n")[1:], ["38", "39", "40", "Error: x"])
        bad = self.job(action="output", job_id=job_id, cursor="oops")
        self.assertTrue(bad["isError"])
        self.assertRegex(self.text(bad), r"^ERR invalid_argument: ")

    def test_list_shows_rows_labels_and_empty_marker(self):
        self.assertEqual(self.text(self.job(action="list")), "0")
        first = self.background("perl -e 'select(undef,undef,undef,30)'", label="build główny")
        second = self.background("true")
        self.job(action="status", job_id=second, wait_s=10)
        self.run_shell("true")  # Pierwszy plan nie trafia na listę.
        rows = self.text(self.job(action="list")).split("\n")
        self.assertEqual(len(rows), 2)
        self.assertRegex(rows[0], rf'^RUN {first} - \d+s "build główny"$')
        self.assertRegex(rows[1], rf"^DONE {second} 0 \d+s$")
        data = self.job(action="list")["structuredContent"]["jobs"]
        self.assertEqual([j["jobId"] for j in data], [first, second])

    def test_stop_kills_the_whole_group_and_marks_the_job_stopped(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; perl -e 'select(undef,undef,undef,300)' & wait")
        child = self.read_pid()
        result = self.job(action="stop", job_id=job_id, grace_s=3)
        self.assertEqual(self.text(result), f"OK stop {job_id}")
        self.assertEqual(result["structuredContent"]["state"], "stopped")
        self.assertTrue(self.wait_dead(child), "proces potomny przeżył stop")
        self.assertRegex(self.text(self.job(action="status", job_id=job_id)), rf"^STOP {job_id} \d+ \d+s$")
        again = self.job(action="stop", job_id=job_id)
        self.assertEqual(self.text(again), f"OK stop {job_id}")

    def test_stop_with_kill_signal_and_ignored_term(self):
        job_id = self.background("trap '' TERM; perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; wait")
        child = self.read_pid()
        started = time.time()
        self.job(action="stop", job_id=job_id, grace_s=0.5)
        self.assertLess(time.time() - started, 10)
        self.assertTrue(self.wait_dead(child))
        killed = self.background("perl -e 'select(undef,undef,undef,300)'")
        self.assertEqual(self.text(self.job(action="stop", job_id=killed, signal="KILL")), f"OK stop {killed}")

    def test_rerun_starts_a_new_job_with_the_same_command_and_label(self):
        job_id = self.background("echo powtórka", label="powtarzalne")
        self.job(action="status", job_id=job_id, wait_s=10)
        result = self.job(action="rerun", job_id=job_id)
        fresh = result["structuredContent"]["jobId"]
        self.assertNotEqual(fresh, job_id)
        self.assertEqual(self.text(result), f"JOB {fresh}")
        self.assertRegex(self.text(self.job(action="output", job_id=fresh, wait_s=10, until="exit")), rf"^DONE {fresh} 0 \d+s\npowtórka$")
        meta = shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / fresh / "meta.json"))
        self.assertEqual((meta["label"], meta["rerun_of"], meta["background"]), ("powtarzalne", job_id, True))
        self.assertRegex(self.text(self.job(action="rerun")), r"^ERR invalid_argument: ")

    def test_purge_removes_finished_jobs_only(self):
        done = self.background("true")
        running = self.background("perl -e 'select(undef,undef,undef,30)'")
        self.job(action="status", job_id=done, wait_s=10)
        self.assertEqual(self.text(self.job(action="purge", older_than_s=3600)), "OK purge 0")
        self.assertEqual(self.text(self.job(action="purge")), "OK purge 1")
        self.assertRegex(self.text(self.job(action="status", job_id=done)), r"^ERR not_found: ")
        self.assertRegex(self.text(self.job(action="status", job_id=running)), rf"^RUN {running} ")

    def test_jobs_max_limits_concurrent_background_jobs(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_MAX": "2"}):
            self.background("perl -e 'select(undef,undef,undef,30)'")
            self.background("perl -e 'select(undef,undef,undef,30)'")
            refused = self.run_shell("perl -e 'select(undef,undef,undef,30)'", background=True)
            self.assertTrue(refused["isError"])
            self.assertRegex(self.text(refused), r"^ERR limit: .*\nhint: .*action=stop")
            self.assertEqual(self.text(self.run_shell("echo pierwszy plan")), "pierwszy plan")

    def test_lost_job_is_an_error_result(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; wait")
        self.read_pid()
        job_dir = self.root / "jobs" / "sess-shell" / job_id
        meta = shell_jobs.read_json(str(job_dir / "meta.json"))
        os.kill(meta["runner_pid"], 9)
        os.killpg(shell_jobs.read_json(str(job_dir / "pgid"))["pgid"], 9)
        for action in ("status", "output"):
            result = self.job(action=action, job_id=job_id, wait_s=10, until="exit")
            with self.subTest(action=action):
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), rf"^FAIL {job_id} - \d+s")
                self.assertEqual(result["structuredContent"]["state"], "lost")
        self.assertFalse(self.job(action="list")["isError"])

    def test_rerun_checks_the_stored_input_path(self):
        job_id = self.background("cat", stdin="dane\n")
        self.job(action="status", job_id=job_id, wait_s=10)
        job_dir = self.root / "jobs" / "sess-shell" / job_id
        meta = shell_jobs.read_json(str(job_dir / "meta.json"))
        (job_dir / "stdin.txt").unlink()
        missing = self.job(action="rerun", job_id=job_id)
        self.assertTrue(missing["isError"])
        self.assertRegex(self.text(missing), r"^ERR not_found: .*wejścia")
        secret = self.root / "protected" / "key.txt"
        secret.write_text("tajne")
        shell_jobs.write_json(str(job_dir / "meta.json"), dict(meta, stdin_path=str(secret)))
        denied = self.job(action="rerun", job_id=job_id)
        self.assertRegex(self.text(denied), r"^ERR protected_path: ")
        self.assertNotIn("tajne", json.dumps(denied))
        self.assertEqual(self.text(self.job(action="list")).count("\n"), 0)  # Żadne zadanie nie wystartowało po cichu.

    def test_runner_error_is_in_job_data_and_schema(self):
        shell.manager().python = str(self.root / "no-python")
        job_id = self.background("true")
        result = self.job(action="status", job_id=job_id)
        self.assertRegex(self.text(result), rf"^FAIL {job_id} 127 ")
        self.assertIn("FileNotFoundError", result["structuredContent"]["runnerError"])
        self.assertIn("runnerError", shell.TOOLS["Jobs"].output_schema()["properties"])
        self.assertEqual(core.check_against_schema(result["structuredContent"], shell.TOOLS["Jobs"].output_schema()), [])

    def test_parallel_background_starts_respect_jobs_max(self):
        outcomes = []

        def start():
            outcomes.append(self.text(self.run_shell("perl -e 'select(undef,undef,undef,30)'", background=True)))

        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_MAX": "2"}):
            threads = [threading.Thread(target=start) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(len([x for x in outcomes if x.startswith("JOB ")]), 2)
        self.assertEqual(len([x for x in outcomes if x.startswith("ERR limit: ")]), 6)

    def test_rerun_repeats_the_standard_input(self):
        job_id = self.background("cat", stdin="wejście zadania\n")
        self.job(action="status", job_id=job_id, wait_s=10)
        fresh = self.job(action="rerun", job_id=job_id)["structuredContent"]["jobId"]
        self.assertRegex(self.text(self.job(action="output", job_id=fresh, wait_s=10, until="exit")), rf"^DONE {fresh} 0 \d+s\nwejście zadania$")

    def test_foreground_job_output_is_readable_through_its_id(self):
        result = self.run_shell("echo z pierwszego planu")
        read = self.job(action="output", job_id=result["structuredContent"]["jobId"])
        self.assertRegex(self.text(read), r"^DONE job-1 0 \d+s\nz pierwszego planu$")

    def test_stalled_job_is_labelled_stall(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,30)'")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_STALL_S": "1"}):
            time.sleep(1.3)
            result = self.job(action="status", job_id=job_id)
            self.assertRegex(self.text(result), rf"^STALL {job_id} - ")
            self.assertIs(result["structuredContent"]["stalled"], True)
            self.assertGreaterEqual(result["structuredContent"]["idleSeconds"], 1)

    def test_progress_percent_comes_from_the_progress_file_or_output(self):
        job_id = self.background('echo 40% > "$DANACO_CODE_MCP_SHELL_JOB_PROGRESS"; perl -e "select(undef,undef,undef,30)"')
        end = time.time() + 5
        while time.time() < end and "percent" not in self.job(action="status", job_id=job_id)["structuredContent"]:
            time.sleep(0.1)
        self.assertEqual(self.job(action="status", job_id=job_id)["structuredContent"]["percent"], 40.0)

    def test_finish_of_background_job_is_written_to_the_activity_journal(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,0.3)'", label="budowa")
        failed = self.background("exit 3")
        end = time.time() + 10
        rows = []
        while time.time() < end:
            rows = [e for e in activity.iter_events("sess-shell") if e["tool"] == "Jobs"]
            if len(rows) >= 2:
                break
            time.sleep(0.1)
        digests = {e["ref"]: e for e in rows}
        self.assertRegex(digests[job_id]["digest"], r"^Zadanie budowa zakończone: kod 0, \d+,\d s$")
        self.assertEqual(digests[job_id]["status"], "ok")
        self.assertRegex(digests[failed]["digest"], rf"^Zadanie {failed} zakończone z kodem 3, ")
        self.assertEqual((digests[failed]["status"], digests[failed]["exit_code"]), ("exited", 3))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIGEST": "0"}):
            quiet = self.background("true")
            self.job(action="status", job_id=quiet, wait_s=10)
            time.sleep(0.3)
            finished = [e for e in activity.iter_events("sess-shell") if e.get("ref") == quiet and "zakończone:" in e["digest"]]
            self.assertEqual(finished, [])

    def test_stopped_job_is_journaled_as_stopped_and_foreground_exit_code_as_exited(self):
        stopped = self.background("perl -e 'select(undef,undef,undef,300)'", label="serwer")
        self.job(action="stop", job_id=stopped, grace_s=3)
        foreground = self.run_shell("exit 4")
        self.assertTrue(foreground["isError"])
        self.assertRegex(self.text(foreground), rf"^EXIT 4 {DURATION}\n{SHELL_ENDED}$")
        end = time.time() + 10
        finished = []
        while time.time() < end and not finished:
            self.job(action="status", job_id=stopped)
            finished = [e for e in activity.iter_events("sess-shell") if e["tool"] == "Jobs" and e.get("ref") == stopped
                        and e["digest"].startswith("Zadanie serwer")]
            time.sleep(0.1)
        self.assertEqual(len(finished), 1)
        self.assertEqual(finished[0]["status"], "stopped")
        self.assertNotIn("exit_code", finished[0])
        self.assertRegex(finished[0]["digest"], r"^Zadanie serwer zatrzymane po \d+,\d s$")
        self.assertFalse([e for e in activity.iter_events("sess-shell") if e["status"] == "error"])
        shell_events = [e for e in activity.iter_events("sess-shell") if e["tool"] == "Bash"]
        self.assertEqual((shell_events[-1]["status"], shell_events[-1]["exit_code"]), ("exited", 4))

    def test_jobs_are_private_to_the_session(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,30)'")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "other-session"}):
            self.assertRegex(self.text(self.job(action="status", job_id=job_id)), r"^ERR not_found: ")
            self.assertEqual(self.text(self.job(action="list")), "0")
        self.assertRegex(self.text(self.job(action="status", job_id=job_id)), rf"^RUN {job_id} ")

    def test_job_tool_text_passes_the_clean_output_lint(self):
        job_id = self.background("echo a; perl -e 'select(undef,undef,undef,0.2)'; echo b")
        calls = ({"action": "status", "job_id": job_id, "wait_s": 10}, {"action": "output", "job_id": job_id},
                 {"action": "list"}, {"action": "purge"}, {"action": "output", "job_id": "job-77"})
        for arguments in calls:
            for fmt in ("text", "compact"):
                for verbosity in ("normal", "quiet"):
                    result = self.call("Jobs", dict(arguments, format=fmt, verbosity=verbosity))
                    with self.subTest(arguments=arguments, fmt=fmt, verbosity=verbosity):
                        self.assertEqual(core.lint_text(self.text(result), fmt), [])
                        self.assertEqual(core.check_against_schema(result["structuredContent"],
                                                                    shell.TOOLS["Jobs"].output_schema()), [])


class SurvivalAndProtocolTests(ShellCase):
    def test_background_job_survives_the_end_of_the_server_process(self):
        env = dict(os.environ, DANACO_CODE_MCP_SHELL_JOBS_DIR=str(self.root / "jobs2"))
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                     "params": {"name": "Bash", "arguments": {"command": "perl -e 'select(undef,undef,undef,1)'; echo przeżyło > survived.txt", "background": True}}}]
        done = subprocess.run([sys.executable, str(SERVER_FILE)], input="\n".join(json.dumps(m) for m in messages) + "\n",
                              capture_output=True, text=True, env=env, timeout=60, cwd=self.root, check=False)
        replies = {message["id"]: message for message in map(json.loads, done.stdout.splitlines()) if "id" in message}
        self.assertEqual(core.strip_mark(replies[2]["result"]["content"][0]["text"]), "JOB job-1")
        end = time.time() + 10
        while time.time() < end and not (self.root / "survived.txt").exists():
            time.sleep(0.1)
        self.assertEqual((self.root / "survived.txt").read_text().strip(), "przeżyło")
        meta = shell_jobs.read_json(str(self.root / "jobs2" / "sess-shell" / "job-1" / "meta.json"))
        end = time.time() + 5
        while time.time() < end and not os.path.exists(str(self.root / "jobs2" / "sess-shell" / "job-1" / "result.json")):
            time.sleep(0.1)
        self.assertEqual(shell_jobs.read_json(str(self.root / "jobs2" / "sess-shell" / "job-1" / "result.json"))["exitCode"], 0)
        self.assertTrue(meta["runner_pid"] > 0)

    def test_stdio_protocol_end_to_end(self):
        env = dict(os.environ, **ONLY_SHELL, CLAUDE_CODE_SESSION_ID="sess-stdio", DANACO_CODE_MCP_SHELL_JOBS_DIR=str(self.root / "jobs3"),
                   GITHUB_TOKEN="nie-powinno-przejść")
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "Bash",
                     "arguments": {"command": "printf 'a\\nb\\n'; env | grep -c TOKEN || true"}}},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "Bash", "arguments": {"command": "x", "zle": 1}}},
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "inne", "arguments": {}}}]
        done = subprocess.run([sys.executable, str(SERVER_FILE)], input="\n".join(json.dumps(m) for m in messages) + "\n",
                              capture_output=True, text=True, env=env, timeout=60, cwd=self.root, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        replies = {message["id"]: message for message in map(json.loads, done.stdout.splitlines()) if "id" in message}
        self.assertEqual(replies[1]["result"]["serverInfo"]["name"], "Danaco")
        self.assertEqual(core.strip_mark(replies[2]["result"]["content"][0]["text"]), "a\nb\n0")
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertEqual(replies[4]["error"]["code"], -32602)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
