# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/test_session_summary.py
# Responsibility:   Testy pulpitu sesji `session.json` w programie Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy pulpitu sesji `session.json` w programie Session: liczniki, zadania, budowa z plików przy kilku procesach, maskowanie,
przełączniki i ograniczanie zapisów. Zadania czyta `read_state` programu Tasks; zadania w tle i agentów zastępują
źródła `stub_jobs` i `stub_agents` (ich właściwe czytniki testują programy shell i agents)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

import server_case
import stub_agents
import stub_jobs
from danaco_core import activity, results_output, session_summary
from danaco_core import mcp_core as core
from danaco_session import tools as session_tools

SESSION = "sess-summary"
CONTROL_PREFIXES = server_case.CONTROL_PREFIXES
KEEP = server_case.KEEP


class SummaryCase(unittest.TestCase):
    """Osobne katalogi tymczasowe; serwery Session i Tasks wysyłają odpowiedzi do listy."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.env = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "CLAUDE_CODE_SESSION_ID": SESSION, "CLAUDE_CONFIG_DIR": str(self.root / "config"),
            "DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "results"),
            "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"), "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache"),
            "DANACO_CODE_MCP_TASKS_DIR": str(self.root / "tasks"), "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full",
            "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"})
        self.env.start()
        for name in [n for n in os.environ if n.startswith(CONTROL_PREFIXES) and n not in KEEP]:
            os.environ.pop(name)
        os.environ.pop("DANACO_SESSION", None)
        os.environ.pop("MAX_MCP_OUTPUT_TOKENS", None)
        session_summary._SLOTS.clear()
        session_summary._SCANS.clear()
        self.out: list = []
        self.session = core.Server("Danaco", "test", session_tools.tool_definitions, session_tools.INSTRUCTIONS, emit=self.out.append)
        tasks_module = server_case.tasks_tools()
        self.tasks = (core.Server("Danaco", "test", tasks_module.tool_definitions, tasks_module.INSTRUCTIONS, area="TASKS",
                                  emit=self.out.append) if tasks_module else None)
        self.readers = dict(session_summary.READER_MODULES)
        session_summary.READER_MODULES.update(jobs="stub_jobs", agents="stub_agents")
        if tasks_module:
            session_summary.READER_MODULES["tasks"] = "danaco_tasks.store"
        stub_jobs.ITEMS.clear()
        stub_agents.ITEMS.clear()

    def tearDown(self) -> None:
        session_summary.flush()
        session_summary.READER_MODULES.clear()
        session_summary.READER_MODULES.update(self.readers)
        stub_jobs.ITEMS.clear()
        stub_agents.ITEMS.clear()
        self.env.stop()
        self.tmp.cleanup()

    # Poniżej leżą narzędzia pomocnicze.
    def invoke(self, server: core.Server, name: str, arguments: dict) -> dict:
        self.out.clear()
        server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, sync=True)
        self.assertEqual(len(self.out), 1)
        return self.out[0]["result"]

    def tick(self) -> dict:
        """Jedno wywołanie zakończone powodzeniem (zlicza się w `calls` i `ok`)."""
        return self.invoke(self.session, "Report", {"action": "config"})

    def record(self, tool: str, status: str, target: str, digest: str, **options) -> None:
        """Zapisuje zdarzenie wprost do dziennika sesji (zamiast wywołania narzędzia innego programu)."""
        event = activity.make_event(SESSION, tool, "read", status, target, digest, **options)
        activity.record(event, force=True, notify=True)

    @staticmethod
    def start_job(label: str = "") -> None:
        """Dodaje trwające zadanie w tle do źródła zastępczego sekcji `jobs` (od chwili bieżącej)."""
        number = len(stub_jobs.ITEMS) + 1
        stub_jobs.ITEMS.append({"id": f"job-{number}", "state": "running", "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "label": label, "exit_code": None})

    def create_task(self, subject: str, **fields) -> str:
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        return self.invoke(self.tasks, "TaskCreate", {"subject": subject, **fields})["structuredContent"]["created"][0]

    @property
    def directory(self) -> Path:
        return Path(results_output.session_dir(SESSION))

    def summary(self) -> dict:
        return json.loads((self.directory / "session.json").read_text(encoding="utf-8"))

    def await_summary(self, condition, seconds: float = 8.0) -> dict:
        """Pulpit po spełnieniu warunku (zapisy w oknie 500 ms łączą się w jeden, więc stan końcowy pojawia się z opóźnieniem)."""
        end, last = time.time() + seconds, None
        while time.time() < end:
            try:
                last = self.summary()
            except (OSError, ValueError):
                last = None
            if last is not None and condition(last):
                return last
            time.sleep(0.05)
        self.fail(f"Pulpit nie osiągnął oczekiwanego stanu: {json.dumps(last, ensure_ascii=False)[:1500]}")


class CountersTests(SummaryCase):
    def test_fresh_session_after_one_call(self):
        self.tick()
        data = self.summary()  # Pierwszy zapis jest natychmiastowy.
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["session"], SESSION)
        self.assertEqual(data["server"], "Danaco")
        self.assertEqual(data["counters"]["calls"], 1)
        self.assertEqual(data["counters"]["ok"], 1)
        self.assertFalse(data["counters"]["partial"])
        self.assertEqual(data["tasks"]["total"], 0)
        self.assertEqual(data["jobs"], [])
        self.assertEqual(data["agents"], [])
        self.assertEqual(data["running"], [])
        self.assertEqual(len(data["last_events"]), 1)
        self.assertEqual(data["results_dir"], str(self.directory))
        self.assertEqual(oct((self.directory / "session.json").stat().st_mode & 0o777), "0o660")
        self.assertTrue(all(len(text) <= 200 for text in data["last_events"]))

    def test_denied_and_overflow_are_counted(self):
        self.record("Read", "denied", "protected/secret.txt", "Ścieżka chroniona")
        self.record("Read", "ok", "big.txt", "Odczytano 400 wierszy", truncated=True)
        data = self.await_summary(lambda d: d["counters"]["calls"] == 2)
        self.assertEqual(data["counters"]["denied"], 1)
        self.assertEqual(data["counters"]["truncated"], 1)
        self.assertIn("wyniki ucięte: 1", data["warnings"])

    def test_incremental_scan_recounts_after_file_shrinks_or_is_replaced(self):
        self.tick()
        self.tick()
        self.await_summary(lambda d: d["counters"]["calls"] == 2)
        scan = session_summary._SCANS[str(self.directory)]
        offset = scan["offset"]
        self.assertGreater(offset, 0)
        log = self.directory / "activity.jsonl"
        first_line = log.read_bytes().split(b"\n")[0] + b"\n"
        log.write_bytes(first_line)  # Plik zmalał.
        data = session_summary.build(str(self.directory))
        self.assertEqual(data["counters"]["calls"], 1)
        log.unlink()
        self.assertEqual(session_summary.build(str(self.directory))["counters"]["calls"], 0)

    def test_running_calls_without_end_event_are_listed(self):
        rows = [{"v": 1, "seq": 1, "ts": "2026-11-05T10:00:00Z", "tool": "shell", "status": "running", "phase": "start", "target": "sleep 9",
                 "corr": "c1"},
                {"v": 1, "seq": 2, "ts": "2026-11-05T10:00:01Z", "tool": "web_fetch", "status": "running", "phase": "start", "target": "http://x",
                 "corr": "c2"},
                {"v": 1, "seq": 3, "ts": "2026-11-05T10:00:02Z", "tool": "web_fetch", "status": "ok", "phase": "end", "target": "http://x",
                 "corr": "c2"}]
        self.directory.mkdir(parents=True)
        (self.directory / "activity.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows) + '{"niepełny', encoding="utf-8")
        data = session_summary.build(str(self.directory))
        self.assertEqual(data["running"], [{"tool": "shell", "target": "sleep 9", "since": "2026-11-05T10:00:00Z", "progress_pct": None}])
        self.assertEqual(data["counters"]["calls"], 1)  # Niepełny ostatni wiersz nie jest liczony.


class SourcesTests(SummaryCase):
    def test_tasks_counters(self):
        self.create_task("pierwsze", due="2000-01-01")
        self.create_task("drugie", blockedBy=["1"])
        self.create_task("trzecie", status="blocked")
        data = self.await_summary(lambda d: d["tasks"]["total"] == 3)
        self.assertEqual(data["tasks"]["open"], 3)
        self.assertEqual(data["tasks"]["blocked"], 1)
        self.assertEqual(data["tasks"]["overdue"], 1)
        self.assertEqual(data["tasks"]["ready"], 1)
        self.assertEqual(data["tasks"]["pending"], 2)
        self.assertIn("zadania po terminie: 1", data["warnings"])

    def test_jobs_and_agents_sections_come_from_the_declared_readers(self):
        self.start_job("pauza")
        stub_agents.ITEMS.append({"number": 2, "state": "working", "cost_usd": 0.5, "turns": 3})
        data = session_summary.build(str(self.directory), session=SESSION)
        self.assertEqual([(job["id"], job["state"], job["label"]) for job in data["jobs"]], [("job-1", "running", "pauza")])
        self.assertEqual([(agent["number"], agent["state"]) for agent in data["agents"]], [(2, "working")])

    def test_failing_reader_gives_an_empty_section(self):
        with mock.patch.dict(session_summary.READER_MODULES, {"jobs": "module.that.does.not.exist"}):
            self.assertEqual(session_summary.build(str(self.directory), session=SESSION)["jobs"], [])

    def test_missing_sources_give_zeros_and_empty_lists(self):
        data = session_summary.build(str(self.directory))
        self.assertEqual(data["tasks"], dict.fromkeys(session_summary.TASK_KEYS, 0))
        self.assertEqual((data["jobs"], data["running"], data["last_events"]), ([], [], []))
        self.assertEqual(data["results"]["files"], 0)

    def test_tasks_program_declares_the_reader_module_and_session_declares_the_renderer(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        from danaco_session import program as session_program
        from danaco_tasks import program as tasks_program
        self.assertEqual(tasks_program.program().readers, {"tasks": "danaco_tasks.store"})
        self.assertEqual(session_program.program().status_renderer, "danaco_session.status")
        self.assertEqual(session_program.program().readers, {})

    def test_reader_works_without_core(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        from danaco_tasks import store as tasks_store
        path = self.root / "tasks" / "s.json"
        store = tasks_store.TaskStore(str(path))
        store.create([{"subject": "a", "due": "2000-01-01T00:00"}, {"subject": "b", "status": "completed"}])
        self.assertEqual(tasks_store.read_state(str(path))["done"], 1)
        self.assertEqual(tasks_store.read_state(str(path))["overdue"], 1)
        self.assertEqual(tasks_store.read_state(str(self.root / "missing.json"))["total"], 0)

    def test_task_store_reports_changes_to_notify_hook(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        from danaco_tasks import store as tasks_store
        reasons: list[str] = []
        store = tasks_store.TaskStore(str(self.root / "tasks" / "n.json"), notify=reasons.append)
        store.create([{"subject": "a"}])
        store.update(["1"], {"status": "completed"})
        self.assertEqual(reasons, ["tasks", "tasks"])

    def test_notify_failure_does_not_break_the_change(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        from danaco_tasks import store as tasks_store

        def broken(_reason: str) -> None:
            raise RuntimeError("pulpit niedostępny")
        store = tasks_store.TaskStore(str(self.root / "tasks" / "b.json"), notify=broken)
        self.assertEqual(store.create([{"subject": "a"}])["created"], ["1"])


class MultiProcessTests(SummaryCase):
    """Drugi proces jednej sesji jako serwer Danaco po stdio: pulpit składa się z plików obu procesów."""

    def spawn_tasks_server(self, subject: str) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith(CONTROL_PREFIXES) or k in KEEP}
        env.update(HOME=str(self.root))
        call = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "TaskCreate", "arguments": {"subject": subject}}}
        subprocess.run([sys.executable, str(ROOT / "services" / "server" / "src" / "mcp_server.py")], input=json.dumps(call) + "\n", text=True,
                       capture_output=True, env=env, timeout=60, check=True)

    def test_session_process_then_tasks_process(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        self.tick()
        self.spawn_tasks_server("z drugiego procesu")
        data = self.summary()  # Zapis końcowy podprocesu jest ostatnim zapisem.
        self.assertEqual(data["counters"]["calls"], 2)
        self.assertEqual(data["tasks"]["total"], 1)
        self.assertEqual(data["server"], "Danaco")

    def test_tasks_process_then_session_process(self):
        if self.tasks is None:
            self.skipTest(server_case.TASKS_REASON)
        self.spawn_tasks_server("z drugiego procesu")
        self.tick()  # Proces testu nie zna zadania z pamięci: odczyt z pliku stanu.
        data = self.await_summary(lambda d: d["counters"]["calls"] == 2)
        self.assertEqual(data["tasks"]["total"], 1)


class MaskingAndSwitchTests(SummaryCase):
    def test_credentials_in_target_are_masked_in_last_events(self):
        secret = "abcdefghijklmnopqrstuvwxyz123456"
        self.record("Read", "ok", f"TOKEN={secret}.txt", "Odczytano 1 wiersz")
        text = (self.directory / "session.json").read_text(encoding="utf-8")
        self.assertNotIn(secret, text)
        self.assertIn("ZAMASKOWANO", self.summary()["last_events"][0])

    def test_switch_off_creates_no_file(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SESSION_SUMMARY": "0"}):
            self.tick()
            session_summary.flush()
        self.assertTrue((self.directory / "activity.jsonl").exists())
        self.assertFalse((self.directory / "session.json").exists())
        self.assertFalse((self.directory / "session.json.lock").exists())

    def test_core_head_off_creates_no_file(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ENABLED": "0"}):
            self.record("Read", "ok", "a.txt", "Odczytano 1 wiersz")
        self.assertFalse((self.directory / "session.json").exists())

    def test_all_strings_are_short_and_masked(self):
        data = session_summary._clean({"a": "x" * 500, "b": ["Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789"], "n": 3})
        self.assertLessEqual(len(data["a"]), 200)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz0123456789", json.dumps(data))
        self.assertEqual(data["n"], 3)


class ThrottleTests(SummaryCase):
    def test_burst_of_events_is_merged_and_last_state_is_written(self):
        renames: list[str] = []
        real_replace = os.replace

        def counting(source, destination, *args, **kwargs):
            if str(destination).endswith("session.json"):
                renames.append(str(destination))
            return real_replace(source, destination, *args, **kwargs)

        started = time.time()
        with mock.patch("os.replace", side_effect=counting):
            for _ in range(200):
                self.tick()
            elapsed = time.time() - started
            data = self.await_summary(lambda d: d["counters"]["calls"] == 200)
        self.assertEqual(data["counters"]["calls"], 200)
        self.assertGreaterEqual(len(renames), 1)
        self.assertLessEqual(len(renames), int(elapsed / session_summary.WINDOW_S) + 4)
        self.assertLess(len(renames), 100)

    def test_first_refresh_is_immediate_and_later_ones_wait_for_the_window(self):
        self.tick()
        self.assertEqual(self.summary()["counters"]["calls"], 1)
        self.tick()
        self.assertEqual(self.summary()["counters"]["calls"], 1)  # W oknie zapis następuje dopiero po jego upływie.
        self.await_summary(lambda d: d["counters"]["calls"] == 2)

    def test_flush_writes_pending_state_immediately(self):
        self.tick()
        self.tick()
        session_summary.flush()
        self.assertEqual(self.summary()["counters"]["calls"], 2)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
