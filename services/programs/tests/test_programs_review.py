# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_review.py
# Responsibility:   Testy regresji ustaleń przeglądu kodu programu Programs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji ustaleń przeglądu kodu programu Programs: synchronizacja katalogu w trybie remote, przeładowanie przydziału,
powiadomienia o zmianie kategorii, pliki wejściowe ProgramsRun, błędy po starcie zadania i skille maszyn spoza przydziału."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import programs_support as support
from programs_support import Client, preview_events, write_json

from danaco_programs import run as programs_run
from danaco_programs import server

FAKE_FAIL = "#!/bin/sh\necho \"$0 pid=$$ parent=$PPID $*\" >> '{log}'\nexit 255\n"
MACHINES = {"command": "danaco-vm", "queue": ["nexus"], "common_skill": "maszyny-wirtualne",
            "vms": {"windows": {"system": "Windows 11", "slots": 1, "skill": "maszyna-windows"},
                    "linux": {"system": "Debian 13", "slots": 1, "skill": "maszyna-linux"}}}
MACHINE_SKILLS = {"maszyna-windows": "Skill windows.\n", "maszyna-linux": "Skill linux.\n", "maszyny-wirtualne": "Skill wspólny.\n"}


def wait_for(condition, seconds: float = 15.0) -> bool:
    waiter = threading.Event()
    for _ in range(int(seconds / 0.1)):
        if condition():
            return True
        waiter.wait(0.1)
    return condition()


class ReviewTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.clients: list[Client] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.close()
        self.tmp.cleanup()

    def start(self, env: dict[str, str]) -> Client:
        client = Client(env)
        self.clients.append(client)
        return client

    def text(self, reply: dict) -> str:
        return reply["result"]["content"][0]["text"]


class RemoteWithoutNexusTests(ReviewTestCase):
    """Ustalenie 1 i 9: brak nexusa w trybie remote nie blokuje serwera i nie wywołuje ssh ani rsync przy każdym żądaniu."""

    def setUp(self) -> None:
        super().setUp()
        self.catalog = support.build_catalog(self.root)
        self.log = self.root / "network.log"
        for name in ("rsync", "ssh"):
            fake = self.root / "bin" / name
            fake.parent.mkdir(exist_ok=True)
            fake.write_text(FAKE_FAIL.format(log=self.log), encoding="utf-8")
            fake.chmod(0o755)
        self.env = dict(support.base_environment(self.root, self.catalog), DANACO_CODE_MCP_PROGRAMS_MODE="remote",
                        DANACO_CODE_MCP_NEXUS_HOST="nexus.invalid", PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")

    def attempts(self, program: str) -> int:
        lines = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        return sum(1 for line in lines if line.split()[0].endswith("/" + program))

    def test_failed_synchronization_is_attempted_once_and_in_background(self):
        client = self.start(self.env)
        for _ in range(3):
            client.request("tools/list")
        client.call("VmCatalog")
        client.call("ProgramsCatalog")
        self.assertTrue(wait_for(lambda: self.attempts("rsync") >= 1))
        client.request("tools/list")
        client.call("ProgramsCatalog")
        self.assertEqual(self.attempts("rsync"), 1, self.log.read_text(encoding="utf-8"))
        self.assertIn("nie udało się odświeżyć katalogu", self.text(client.call("SearchPrograms", {"query": "jq"})))

    def test_run_without_nexus_remembers_failure_and_reports_in_preview(self):
        client = self.start(self.env)
        for _ in range(3):
            reply = client.call("ProgramsRun", {"command": "true"})
            self.assertTrue(reply["result"]["isError"])
        self.assertEqual(self.attempts("ssh"), 1)
        states = [event["state"] for event in preview_events(self.root, "process")]
        self.assertEqual(states.count("error"), 3)

    def test_account_failure_is_remembered_by_run_module(self):
        with mock.patch.dict(programs_run._ACCOUNT, clear=True), mock.patch.dict(programs_run._FAILURE, {"at": float("-inf")}), \
                mock.patch.object(programs_run.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 30)) as runner:
            self.assertIsNone(programs_run.nexus_account(False, ["ssh"], "nexus.invalid"))
            self.assertIsNone(programs_run.nexus_account(False, ["ssh"], "nexus.invalid"))
        self.assertEqual(runner.call_count, 1)


class ReloadAndCatalogChangeTests(ReviewTestCase):
    """Ustalenia 3 i 4: przeładowanie przydziału i zmiana kategorii wysyłają powiadomienia także przy wywołaniu innego programu."""

    def setUp(self) -> None:
        super().setUp()
        self.catalog = support.build_catalog(self.root, vms={"command": "danaco-vm", "vms": {"linux": {"system": "Debian 13"}}})
        self.env = dict(support.base_environment(self.root, self.catalog), DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD="1")

    def assign(self, data: dict) -> Path:
        path = self.root / "assignment.json"
        write_json(path, data)
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))
        return path

    def methods(self, client: Client) -> list[str]:
        return sorted(note["method"] for note in client.notes)

    def test_reload_is_triggered_by_call_of_another_program(self):
        write_json(self.root / "assignment.json", {"categories": ["data"]})
        client = self.start(dict(self.env, DANACO_CODE_MCP_ASSIGNMENT=str(self.root / "assignment.json")))
        self.assertNotIn("ProgramsVideo", [tool["name"] for tool in client.request("tools/list")["result"]["tools"]])
        self.assign({"categories": ["data", "video"]})
        client.call("VmCatalog")
        self.assertIn("notifications/tools/list_changed", self.methods(client))
        self.assertIn("ProgramsVideo", [tool["name"] for tool in client.request("tools/list")["result"]["tools"]])

    def test_newly_assigned_category_tool_works_at_first_call(self):
        write_json(self.root / "assignment.json", {"categories": ["data"]})
        client = self.start(dict(self.env, DANACO_CODE_MCP_ASSIGNMENT=str(self.root / "assignment.json")))
        client.request("tools/list")
        self.assign({"categories": ["data", "video"]})
        reply = client.call("ProgramsVideo")
        self.assertNotIn("error", reply)
        self.assertIn("ffmpeg9", self.text(reply))

    def test_new_category_in_registry_notifies_lists(self):
        client = self.start(self.env)
        self.assertNotIn("ProgramsAudio", [tool["name"] for tool in client.request("tools/list")["result"]["tools"]])
        self.assertEqual(client.notes, [])
        registry = self.catalog / "registry" / "audio.json"
        write_json(registry, {"tools": [{"command": "sox", "category": "audio", "purpose": "obrabia dźwięk"}]})
        write_json(self.catalog / "categories.json", {**support.CATEGORIES, "audio": "Dźwięk."})
        os.utime(registry, ns=(registry.stat().st_atime_ns, registry.stat().st_mtime_ns + 5_000_000_000))
        client.call("ProgramsCatalog")
        self.assertIn("notifications/tools/list_changed", self.methods(client))
        self.assertIn("ProgramsAudio", [tool["name"] for tool in client.request("tools/list")["result"]["tools"]])

    def test_unchanged_catalog_sends_nothing(self):
        client = self.start(self.env)
        client.request("tools/list")
        client.call("ProgramsCatalog")
        client.call("SearchPrograms", {"query": "jq"})
        self.assertEqual(client.notes, [])


class RunInputTests(ReviewTestCase):
    """Ustalenia 7 i 8: nazwy plików wejściowych i błędy po starcie zadania."""

    def test_repeated_input_names_are_rejected(self):
        with self.assertRaises(server.ArgumentError) as caught:
            server.input_files({"files": [str(self.root / "a" / "x.txt"), str(self.root / "b" / "x.txt")]})
        self.assertIn("x.txt", str(caught.exception))
        self.assertEqual(len(server.input_files({"files": [str(self.root / "a" / "x.txt"), str(self.root / "b" / "y.txt")]})), 2)

    def test_run_with_repeated_names_reports_error_without_creating_job(self):
        catalog = support.build_catalog(self.root)
        env = support.base_environment(self.root, catalog)
        for directory in ("a", "b"):
            (self.root / directory).mkdir()
            (self.root / directory / "x.txt").write_text("x", encoding="utf-8")
        client = self.start(env)
        reply = client.call("ProgramsRun", {"command": "true", "files": [str(self.root / "a" / "x.txt"), str(self.root / "b" / "x.txt")]})
        self.assertIn("nazwy muszą być różne", json.dumps(reply, ensure_ascii=False))
        self.assertEqual(list((self.root / "exchange").rglob("input")), [])

    def test_unwritable_results_dir_fails_before_the_command_runs(self):
        catalog = support.build_catalog(self.root)
        client = self.start(support.base_environment(self.root, catalog))
        (self.root / "blocker").write_text("to nie katalog", encoding="utf-8")
        marker = self.root / "ran"
        reply = client.call("ProgramsRun", {"command": f"touch {marker}", "results_dir": str(self.root / "blocker" / "results")})
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("Nie można założyć katalogu wyników", self.text(reply))
        self.assertFalse(marker.exists())
        self.assertEqual(preview_events(self.root, "process"), [])

    def test_protected_input_and_results_dir_are_blocked_before_the_command_runs(self):
        catalog = support.build_catalog(self.root)
        env = support.base_environment(self.root, catalog)
        secret = self.root / "secret"
        secret.mkdir()
        (secret / "key.txt").write_text("x", encoding="utf-8")
        env["DANACO_CODE_MCP_FILES_PATHS_PROTECTED"] = str(secret)
        client = self.start(env)
        marker = self.root / "ran"
        reply = client.call("ProgramsRun", {"command": f"touch {marker}", "files": [str(secret / "key.txt")]})
        self.assertIn("Ścieżka chroniona: files: key.txt", self.text(reply))
        reply = client.call("ProgramsRun", {"command": f"touch {marker}", "results_dir": str(secret / "results")})
        self.assertIn("Ścieżka chroniona: results_dir", self.text(reply))
        self.assertFalse(marker.exists())
        self.assertFalse((secret / "results").exists())

    def test_fetch_timeout_is_reported_as_fetch_error(self):
        job = server.RunJob("true", [], 10, "j", str(self.root / "job"), str(self.root / "results"), True, {})
        with mock.patch.object(server.subprocess, "run", side_effect=subprocess.TimeoutExpired("rsync", 600)):
            self.assertIn("TimeoutExpired", server.fetch_results(job))

    def test_unexpected_exception_after_start_marks_preview_as_error(self):
        catalog = support.build_catalog(self.root)
        env = support.base_environment(self.root, catalog)
        client = self.start(env)
        reply = client.call("ProgramsRun", {"command": "true", "results_dir": str(self.root / "results"), "timeout_s": 10})
        self.assertFalse(reply["result"]["isError"])
        self.assertEqual([event["state"] for event in preview_events(self.root, "process")][-1], "ok")
        with mock.patch.object(server, "finish_job", side_effect=RuntimeError("awaria")), \
                mock.patch.object(server, "nexus_account", return_value="konto"), \
                mock.patch.object(server, "stage_job", return_value=None), \
                mock.patch.object(server, "EXCHANGE", str(self.root / "exchange")):
            with mock.patch.object(server.preview, "emit") as emitted, self.assertRaises(RuntimeError):
                server.tool_run({"command": "true", "results_dir": str(self.root / "other")})
        self.assertEqual([call.kwargs["state"] for call in emitted.call_args_list], ["running", "error"])


class MachineSkillsTests(ReviewTestCase):
    """Ustalenie 2 (strona Programs): prompty skilli maszyn spoza przydziału maszyn nie są wystawiane."""

    def prompt_names(self, vms_section: dict | None) -> list[str]:
        catalog = support.build_catalog(self.root, skills={**support.SKILLS, **MACHINE_SKILLS}, vms=MACHINES)
        data: dict = {"all": True}
        if vms_section is not None:
            data["vms"] = vms_section
        write_json(self.root / "assignment.json", data)
        client = self.start(dict(support.base_environment(self.root, catalog), DANACO_CODE_MCP_ASSIGNMENT=str(self.root / "assignment.json")))
        return [prompt["name"] for prompt in client.request("prompts/list")["result"]["prompts"]]

    def test_prompts_of_machines_outside_zones_are_hidden(self):
        names = self.prompt_names({"zones": ["linux"], "all": False})
        self.assertIn("maszyna-linux", names)
        self.assertIn("maszyny-wirtualne", names)
        self.assertNotIn("maszyna-windows", names)

    def test_without_vms_section_all_machine_prompts_stay(self):
        names = self.prompt_names(None)
        self.assertIn("maszyna-linux", names)
        self.assertIn("maszyna-windows", names)

    def test_no_zones_hides_common_machine_skill_too(self):
        names = self.prompt_names({"zones": [], "all": False})
        for hidden in ("maszyna-linux", "maszyna-windows", "maszyny-wirtualne"):
            self.assertNotIn(hidden, names)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
