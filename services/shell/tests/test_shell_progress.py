# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_progress.py
# Responsibility:   `Bash`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""`Bash`: pola `progress_regex` i `notify`, procent w powiadomieniach postępu, filtr powiadomienia o końcu zadania w tle,
pola stanu zadania i odnośniki wyniku. Serwer działa po stdio w osobnym procesie; funkcje czyste i odnośniki sprawdza się w procesie testu."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))
sys.path.insert(0, str(TESTS))

from danaco_core import mcp_core as core  # noqa: E402
from danaco_core import mcp_resources  # noqa: E402
from danaco_shell import jobs as shell_jobs  # noqa: E402
from danaco_shell import tools as SHELL  # noqa: E402

SHELL_SERVER = ROOT / "services" / "server" / "src" / "mcp_server.py"
PERCENT_COMMAND = "for i in 1 2 3; do echo $((i*33))%; perl -e 'select(undef,undef,undef,0.7)'; done"
PERCENT_REGEX = r"(\d+)%"
PERCENT_SUFFIX = re.compile(r" · (\d+(?:\.\d+)?) %$")
FAST = {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0", "DANACO_CODE_MCP_CORE_PROGRESS_INTERVAL_MS": "300"}
QUIET_PERIOD_S = 1.0


def server_environment(tmp: str) -> dict[str, str]:
    """Zwraca środowisko procesu serwera: katalogi sesji, zadań i dziennika w katalogu tymczasowym testu."""
    return {"PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": tmp, "DANACO_SESSION": tmp, "DANACO_CODE_MCP_CORE_RESULTS_DIR": f"{tmp}/activity",
            "DANACO_CODE_MCP_SHELL_JOBS_DIR": f"{tmp}/jobs", "DANACO_CODE_MCP_CORE_AUDIT_FILE": f"{tmp}/audit.jsonl",
            "DANACO_CODE_MCP_CORE_CACHE_DIR": f"{tmp}/cache", "HOME": tmp, "DANACO_CODE_MCP_SHELL_BASH": "1",
            "DANACO_CODE_MCP_SHELL_FOLLOW": os.environ.get("DANACO_CODE_MCP_SHELL_FOLLOW", "0")}


class StdioServer:
    """Serwer Danaco (plik mcp_server.py) w osobnym procesie; komunikaty wyjścia trafiają do listy w kolejności odbioru."""

    def __init__(self, tmp: str, extra_env: dict[str, str] | None = None) -> None:
        env = server_environment(tmp)
        env.update(extra_env or {})
        self.tmp, self.next_id = tmp, 0
        self.process = subprocess.Popen(["env", "-i", *[f"{key}={value}" for key, value in env.items()], "/usr/bin/python3", "-I", str(SHELL_SERVER)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=tmp)
        self.messages: list[dict] = []
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        self.request("initialize", {"protocolVersion": "2025-06-18"})

    def _read(self) -> None:
        for line in self.process.stdout:
            with self.lock:
                self.messages.append(json.loads(line))

    def snapshot(self) -> list[dict]:
        with self.lock:
            return list(self.messages)

    def request(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        self.next_id += 1
        ident = self.next_id
        message: dict = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            message["params"] = params
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for reply in self.snapshot():
                if reply.get("id") == ident:
                    return reply
            time.sleep(0.02)
        raise AssertionError(f"Brak odpowiedzi na {method} (id {ident}).")

    def call(self, name: str, token: object = None, **arguments: object) -> tuple[dict, list[dict]]:
        """Wywołanie narzędzia; zwraca odpowiedź i komunikaty, które przyszły przed nią."""
        before = len(self.snapshot())
        params: dict = {"name": name, "arguments": arguments}
        if token is not None:
            params["_meta"] = {"progressToken": token}
        reply = self.request("tools/call", params)
        window = self.snapshot()[before:]
        upto = next(index for index, message in enumerate(window) if message.get("id") == reply["id"])
        return reply, window[:upto]

    def after_reply(self, reply: dict) -> list[dict]:
        messages = self.snapshot()
        return messages[next(i for i, message in enumerate(messages) if message.get("id") == reply["id"]) + 1:]

    def logs(self) -> list[dict]:
        return [m for m in self.snapshot() if m.get("method") == "notifications/message" and m["params"]["logger"] == "danaco.shell"]

    def finish(self, job: str, timeout: float = 15.0) -> None:
        self.request("tools/call", {"name": "Jobs", "arguments": {"action": "status", "job_id": job, "wait_s": 3}}, timeout)

    def close(self) -> None:
        self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()


def text_of(reply: dict) -> str:
    return reply["result"]["content"][0]["text"]


def progress_texts(messages: list[dict]) -> list[str]:
    return [m["params"].get("message", "") for m in messages if m.get("method") == "notifications/progress"]


class StdioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory(prefix="shell-progress-")
        self.addCleanup(self.dir.cleanup)
        self.servers: list[StdioServer] = []
        self.addCleanup(lambda: [server.close() for server in self.servers])

    def start(self, **env: str) -> StdioServer:
        server = StdioServer(tempfile.mkdtemp(dir=self.dir.name), env)
        self.servers.append(server)
        return server

    # Pierwszy przypadek: procent w powiadomieniach postępu (wyjście trafia do pliku zadania, więc ticker czyta jego koniec).
    def test_percent_grows_in_progress_notifications(self) -> None:
        server = self.start(**FAST)
        reply, before = server.call("Bash", token="p1", command=PERCENT_COMMAND, progress_regex=PERCENT_REGEX)
        percents = [float(found.group(1)) for text in progress_texts(before) if (found := PERCENT_SUFFIX.search(text))]
        self.assertGreaterEqual(len(percents), 2, progress_texts(before))
        self.assertEqual(percents, sorted(percents), "Procent nie maleje.")
        self.assertGreaterEqual(percents[-1], 66)
        self.assertTrue(any(text.startswith("for i in 1 2 3") and " wierszy · " in text for text in progress_texts(before)))
        self.assertEqual(text_of(reply).splitlines()[-3:], ["33%", "66%", "99%"])

    # Drugi przypadek: tekst wyniku pozostaje bez zmian.
    def test_result_text_is_identical_with_progress_regex(self) -> None:
        server = self.start(**FAST)
        with_regex, _ = server.call("Bash", command="echo 10%; echo 50%", progress_regex=PERCENT_REGEX)
        plain, _ = server.call("Bash", command="echo 10%; echo 50%")
        self.assertEqual(text_of(with_regex), text_of(plain))
        self.assertEqual(with_regex["result"]["content"][0]["type"], plain["result"]["content"][0]["type"])

    def test_no_percent_without_regex_and_variable_is_the_default(self) -> None:
        server = self.start(**FAST)
        _reply, before = server.call("Bash", token="a", command=PERCENT_COMMAND)
        self.assertFalse([text for text in progress_texts(before) if PERCENT_SUFFIX.search(text)])
        server = self.start(DANACO_CODE_MCP_SHELL_PROGRESS_REGEX=PERCENT_REGEX, **FAST)
        _reply, before = server.call("Bash", token="b", command=PERCENT_COMMAND)
        self.assertTrue([text for text in progress_texts(before) if PERCENT_SUFFIX.search(text)])

    # Trzeci przypadek: wyrażenie jest niepoprawne.
    def test_invalid_regex_is_an_argument_error(self) -> None:
        server = self.start()
        reply, _ = server.call("Bash", command="echo x", progress_regex="(")
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("Błąd argumentów: progress_regex: ", text_of(reply))
        too_long, _ = server.call("Bash", command="echo x", progress_regex="a" * 201)
        self.assertTrue(too_long["result"]["isError"])

    # Czwarty przypadek: działa filtr powiadomienia o końcu zadania w tle.
    def finished_logs(self, level: str = "info", command: str = "exit 1", **extra: object) -> list[dict]:
        env = extra.pop("env", {})
        server = self.start(**env)
        server.request("logging/setLevel", {"level": level})
        reply, _ = server.call("Bash", command=command, background=True, **extra)
        self.assertIn("JOB job-1", text_of(reply))
        server.finish("job-1")
        time.sleep(0.6)
        return server.logs()

    def test_notify_none_gives_no_notification(self) -> None:
        self.assertEqual(self.finished_logs(notify="none"), [])

    def test_notify_error_notifies_a_failure_as_warning(self) -> None:
        logs = self.finished_logs(notify="error")
        self.assertEqual([log["params"]["level"] for log in logs], ["warning"])
        self.assertRegex(logs[0]["params"]["data"], r"^job-1 zakończony: kod 1, ")

    def test_notify_error_is_silent_after_success(self) -> None:
        self.assertEqual(self.finished_logs(command="exit 0", notify="error"), [])

    def test_notify_exit_notifies_success_as_info(self) -> None:
        logs = self.finished_logs(command="exit 0", notify="exit")
        self.assertEqual([log["params"]["level"] for log in logs], ["info"])
        self.assertRegex(logs[0]["params"]["data"], r"^job-1 zakończony: kod 0, ")

    def test_variable_is_the_default_when_the_field_is_omitted(self) -> None:
        self.assertEqual(self.finished_logs(env={"DANACO_CODE_MCP_SHELL_JOBS_NOTIFY": "none"}), [])
        self.assertEqual(len(self.finished_logs(env={"DANACO_CODE_MCP_SHELL_JOBS_NOTIFY": "error"})), 1)
        self.assertEqual(len(self.finished_logs(notify="exit", env={"DANACO_CODE_MCP_SHELL_JOBS_NOTIFY": "none"})), 1, "Pole ma pierwszeństwo.")

    def test_notify_without_background_is_accepted_and_has_no_effect(self) -> None:
        server = self.start()
        server.request("logging/setLevel", {"level": "info"})
        reply, _ = server.call("Bash", command="echo x", notify="none")
        self.assertFalse(reply["result"]["isError"])
        self.assertEqual(text_of(reply).splitlines()[-1], "x")
        time.sleep(0.4)
        self.assertEqual(server.logs(), [])

    def test_invalid_notify_value_is_an_argument_error(self) -> None:
        reply, _ = self.start().call("Bash", command="echo x", notify="always")
        self.assertTrue(reply["result"]["isError"])

    # Piąty przypadek: odnośniki zadania w tle; bez zasobu `danaco://job/...` serwer podaje pliki zadania.
    def test_background_result_has_resource_links_to_job_files(self) -> None:
        server = self.start(DANACO_CODE_MCP_CORE_RESOURCES="0")  # Serwer obsługuje zasoby zadań, więc pliki podaje tylko przy wyłączonych zasobach.
        reply, _ = server.call("Bash", command="echo tlo", background=True)
        blocks = reply["result"]["content"]
        self.assertEqual(blocks[0]["type"], "text")
        links = [block for block in blocks if block["type"] == "resource_link"]
        self.assertEqual([link["name"] for link in links], ["job-1 stdout", "job-1 stderr"])
        self.assertTrue(all(link["uri"].startswith("file://") and link["uri"].endswith(("stdout.txt", "stderr.txt")) for link in links))
        server.finish("job-1")

    def test_result_links_off_means_no_blocks(self) -> None:
        server = self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
        reply, _ = server.call("Bash", command="echo tlo", background=True)
        self.assertEqual([block["type"] for block in reply["result"]["content"]], ["text"])
        server.finish("job-1")

    def test_truncated_foreground_output_links_the_full_output_file(self) -> None:
        server = self.start()
        reply, _ = server.call("Bash", command="seq 1 400", max_output_chars=200)
        links = [block for block in reply["result"]["content"] if block["type"] == "resource_link"]
        self.assertEqual([link["name"] for link in links], ["job-1 stdout"])
        self.assertEqual(links[0]["description"], "pełne wyjście")
        path = links[0]["uri"].removeprefix("file://")
        self.assertEqual(Path(path).read_text(encoding="utf-8").splitlines()[-1], "400")
        short, _ = server.call("Bash", command="echo krotko")
        self.assertEqual([block["type"] for block in short["result"]["content"]], ["text"])

    # Szósty przypadek: po przekroczeniu czasu pierwszego planu powiadomienia trafiają do odpowiedzi BG (polecenie działa dalej), a po odpowiedzi nie przychodzi nic.
    def test_timeout_notifies_until_the_reply_and_then_nothing(self) -> None:
        server = self.start(**FAST)
        reply, before = server.call("Bash", token="t1", command="perl -e 'select(undef,undef,undef,30)'")  # Reguła trzech sekund działa bez pola i ustala stałe 3 s.
        self.assertFalse(reply["result"]["isError"])
        self.assertIn("BG job-1 po 3s", text_of(reply))
        self.assertGreaterEqual(len(progress_texts(before)), 1)
        self.assertTrue(all(message["params"]["progressToken"] == "t1" for message in before if message.get("method") == "notifications/progress"))
        time.sleep(QUIET_PERIOD_S)
        self.assertEqual(server.after_reply(reply), [])
        server.request("tools/call", {"name": "Jobs", "arguments": {"action": "stop", "job_id": "job-1", "grace_s": 0}})

    # Siódmy przypadek: testy sprawdzają plik stanu zadania.
    def job_meta(self, server: StdioServer, job: str = "job-1") -> dict:
        found = list(Path(server.tmp, "jobs").glob(f"*/{job}/meta.json"))
        self.assertEqual(len(found), 1)
        return json.loads(found[0].read_text(encoding="utf-8"))

    def test_job_state_file_records_progress_regex_and_notify(self) -> None:
        server = self.start()
        server.call("Bash", command="echo 5%", background=True, progress_regex=PERCENT_REGEX, notify="error")
        server.finish("job-1")
        meta = self.job_meta(server)
        self.assertEqual((meta["progress_regex"], meta["notify"]), (PERCENT_REGEX, "error"))
        server.call("Bash", command="echo 6%", background=True)
        server.finish("job-2")
        meta = self.job_meta(server, "job-2")
        self.assertEqual((meta["progress_regex"], meta["notify"]), ("", "exit"), "Bez pól: domyślne ze zmiennych.")

    def test_job_state_file_records_values_from_variables(self) -> None:
        server = self.start(DANACO_CODE_MCP_SHELL_PROGRESS_REGEX=PERCENT_REGEX, DANACO_CODE_MCP_SHELL_JOBS_NOTIFY="none")
        server.call("Bash", command="echo 7%", background=True)
        server.finish("job-1")
        meta = self.job_meta(server)
        self.assertEqual((meta["progress_regex"], meta["notify"]), (PERCENT_REGEX, "none"))



class RegexPercentTests(unittest.TestCase):
    def test_job_data_percent_comes_from_the_stored_regex(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = shell_jobs.JobManager(directory, "s")
            job = shell_jobs.Job(job_id="job-1", directory=directory, session="s", command="x", cwd=directory, started=time.time(),
                                 progress_regex=r"etap ([\d.]+) proc")
            Path(directory, "stdout.txt").write_text("etap 41.5 proc\n", encoding="utf-8")
            self.assertEqual(SHELL.job_data(manager, job)["percent"], 41.5)
            job.progress_regex = ""
            self.assertNotIn("percent", SHELL.job_data(manager, job), "Bez wyrażenia obowiązuje dotychczasowy odczyt `NN%`.")
            Path(directory, "stdout.txt").write_text("postęp 73%\n", encoding="utf-8")
            self.assertEqual(SHELL.job_data(manager, job)["percent"], 73.0)

    def test_last_numeric_hit_wins_and_is_capped_at_100(self) -> None:
        pattern = re.compile(PERCENT_REGEX)
        self.assertEqual(shell_jobs.regex_percent("10%\n20%\n", pattern), 20.0)
        self.assertEqual(shell_jobs.regex_percent("50%\n250%\n", pattern), 100.0)
        self.assertIsNone(shell_jobs.regex_percent("brak\n", pattern))

    def test_non_numeric_group_is_ignored(self) -> None:
        pattern = re.compile(r"(\w+) done")
        self.assertEqual(shell_jobs.regex_percent("40 done\nabc done\n", pattern), 40.0)
        self.assertIsNone(shell_jobs.regex_percent("abc done\n", pattern))
        self.assertEqual(shell_jobs.regex_percent("12,5 done\n", re.compile(r"([\d,.]+) done")), 12.5)

    def test_pattern_without_group_and_unset_group_give_nothing(self) -> None:
        self.assertIsNone(shell_jobs.regex_percent("50%\n", re.compile(r"\d+%")))
        self.assertIsNone(shell_jobs.regex_percent("x\n", re.compile(r"x(\d+)?")))

    def test_compile_progress_regex_rejects_bad_empty_and_long(self) -> None:
        self.assertIsNone(shell_jobs.compile_progress_regex("("))
        self.assertIsNone(shell_jobs.compile_progress_regex(""))
        self.assertIsNone(shell_jobs.compile_progress_regex("a" * 201))
        self.assertIsNotNone(shell_jobs.compile_progress_regex(PERCENT_REGEX))

    def test_job_percent_reads_the_end_of_both_streams_and_carriage_returns(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            job = shell_jobs.Job(job_id="job-1", directory=directory, session="s", command="x", cwd=directory, progress_regex=PERCENT_REGEX)
            self.assertIsNone(job.progress_pct)
            Path(directory, "stdout.txt").write_text("start\n10%\r55%\r", encoding="utf-8")
            self.assertEqual(job.progress_pct, 55.0)
            time.sleep(0.02)
            Path(directory, "stderr.txt").write_text("\x1b[32m70%\x1b[0m\n", encoding="utf-8")
            self.assertEqual(job.progress_pct, 70.0, "Strumień zapisany później wygrywa.")
            job.progress_regex = ""
            self.assertIsNone(job.progress_pct)

    def test_progress_message_adds_percent_and_remembers_the_last_one(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            job = shell_jobs.Job(job_id="job-1", directory=directory, session="s", command="x", cwd=directory, progress_regex=PERCENT_REGEX)
            Path(directory, "stdout.txt").write_text("33%\n", encoding="utf-8")
            Path(directory, "stderr.txt").write_text("", encoding="utf-8")
            memory: dict = {}
            first = SHELL.progress_message(job, "etykieta", time.monotonic(), memory)
            self.assertRegex(first, r"^etykieta · 00:00:00 · 1 wierszy · 33 %$")
            Path(directory, "stdout.txt").write_text("x" * (shell_jobs.PROGRESS_WINDOW + 10) + "\n", encoding="utf-8")
            self.assertTrue(SHELL.progress_message(job, "etykieta", time.monotonic(), memory).endswith(" · 33 %"), "Pamięć ostatniego procentu.")
            self.assertNotIn("%", SHELL.progress_message(job, "etykieta", time.monotonic()))


class JobLinksTests(unittest.TestCase):
    def job(self, merged: bool = False) -> types.SimpleNamespace:
        return types.SimpleNamespace(job_id="job-4", stdout_path="/tmp/j/stdout.txt", merge_stderr=merged,
                                     stderr_path="/tmp/j/stdout.txt" if merged else "/tmp/j/stderr.txt")

    def blocks(self, job: types.SimpleNamespace, registered: bool) -> list[dict]:
        result = core.ToolResult(text="x")
        with mock.patch.object(mcp_resources, "is_registered", return_value=registered):
            SHELL.background_links(result, job)
            return core.result_link_blocks([], result.links)

    def test_job_resources_are_linked_when_the_process_serves_them(self) -> None:
        self.assertEqual([block["uri"] for block in self.blocks(self.job(), True)],
                         ["danaco://job/job-4/stdout", "danaco://job/job-4/stderr", "danaco://job/job-4/status"])

    def test_job_files_are_linked_when_no_resource_is_registered(self) -> None:
        self.assertEqual([block["uri"] for block in self.blocks(self.job(), False)], ["file:///tmp/j/stdout.txt", "file:///tmp/j/stderr.txt"])

    def test_merged_stderr_has_no_second_file_link(self) -> None:
        self.assertEqual([block["uri"] for block in self.blocks(self.job(True), False)], ["file:///tmp/j/stdout.txt"])


class StatusRowTests(unittest.TestCase):
    def test_percent_suffix_only_on_request(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = shell_jobs.JobManager(directory, "s")
            job = shell_jobs.Job(job_id="job-1", directory=directory, session="s", command="x", cwd=directory, started=time.time(),
                                 progress_regex=PERCENT_REGEX)
            Path(directory, "stdout.txt").write_text("42%\n", encoding="utf-8")
            plain, with_percent = SHELL.status_row(manager, job), SHELL.status_row(manager, job, with_percent=True)
            self.assertNotIn("%", plain)
            self.assertEqual(with_percent, plain + " · 42 %")
            job.progress_regex = ""
            self.assertEqual(SHELL.status_row(manager, job, with_percent=True), plain)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
