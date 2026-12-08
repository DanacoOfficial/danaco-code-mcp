# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_machines.py
# Responsibility:   Tests of the vm variant against a substitute machine broker on a Unix socket: session order, archive, run in the machine, missing broker, parallel machines.
# Dependencies:     services/git-test/src/danaco_git_test/machines.py, services/git-test/src/danaco_git_test/cli.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy wariantu vm z zastępnikiem brokera maszyn na gnieździe Unix. Zastępnik obsługuje operacje `start`, `przeslij`, `polecenie` i `koniec`
protokołu brokera: rozpakowuje przesłane archiwum i wykonuje polecenie maszyny powłoką bash albo zwraca przygotowane wyjście. Sprawdzane są:
kolejność operacji i zawsze wysyłany `koniec`, zawartość archiwum (drzewo commita i kod pakietu), przebieg w maszynie z ustaleniami z polem
`machine`, brak brokera i odmowa strefy jako krok missing liczony jako niepowodzenie, równoległe maszyny w kolejności planu oraz odrzucenie
niedozwolonych opcji i platform."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import socketserver
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: E402
from danaco_git_test import cli, machines, runs, tool_actions  # noqa: E402


class SubstituteBroker(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Klasa SubstituteBroker jest zastępnikiem brokera maszyn: zapisuje żądania i odpowiada ramkami protokołu brokera."""

    daemon_threads = True

    def __init__(self, path: str, work: str) -> None:
        """Tworzy zastępnik na gnieździe `path`; archiwa są rozpakowywane do katalogu `work`, a ustawienia zachowania są w polach obiektu."""
        self.requests: list[dict] = []
        self.archives: list[bytes] = []
        self.work = work
        self.refused_pools: set[str] = set()
        self.canned: dict[str, str] = {}
        self.delays: dict[str, float] = {}
        self.active = 0
        self.peak_commands = 0
        self.lock = threading.Lock()
        super().__init__(path, BrokerHandler)


class BrokerHandler(socketserver.StreamRequestHandler):
    """Klasa BrokerHandler obsługuje jedno połączenie zastępnika: wiersz JSON żądania, opcjonalne dane i ramki odpowiedzi."""

    def frame(self, **fields: object) -> None:
        """Wysyła ramkę odpowiedzi jako wiersz JSON."""
        self.wfile.write((json.dumps(fields, ensure_ascii=False) + "\n").encode("utf-8"))

    def handle(self) -> None:
        """Wykonuje żądanie według pola `op` i kończy je ramką `koniec`."""
        broker: SubstituteBroker = self.server  # type: ignore[assignment]
        header = json.loads(self.rfile.readline())
        data = self.rfile.read(header["rozmiar"]) if "rozmiar" in header else b""
        with broker.lock:
            broker.requests.append(header)
        pool = header.get("strefa", "")
        if header["op"] == "start" and pool in broker.refused_pools:
            self.frame(typ="koniec", ok=False, blad=f"strefa {pool} nie ma pakietu testowego")
            return
        if header["op"] == "przeslij":
            broker.archives.append(data)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                archive.extractall(broker.work, filter="data")
        if header["op"] == "polecenie":
            with broker.lock:
                broker.active += 1
                broker.peak_commands = max(broker.peak_commands, broker.active)
            time.sleep(broker.delays.get(pool, 0.0))
            with broker.lock:
                broker.active -= 1
            output = broker.canned.get(pool)
            if output is None:
                output = subprocess.run(["bash", "-c", header["polecenie"]], capture_output=True, text=True, check=False).stdout
            for start in range(0, len(output), 4096):
                self.frame(typ="wyjscie", tekst=output[start:start + 4096])
        self.frame(typ="koniec", ok=True, wynik={})


def canned_report(rule: str) -> str:
    """Zwraca wyjście maszyny z raportem JSON za znacznikiem: jeden krok obszaru conflicts z jednym ustaleniem reguły `rule`."""
    finding = {"rule": rule, "path": "c.py", "line": 1, "column": 1, "message": "znacznik konfliktu", "expected": "", "area": "conflicts",
               "ecosystem": "", "fix_applied": False, "reproduction": "", "stack": []}
    report = {"results": [{"area": "conflicts", "name": "znaczniki konfliktu", "status": "fail", "seconds": 0.1, "detail": [], "findings": [finding]}]}
    return "przygotowanie\n" + machines.REPORT_MARK + "\n" + json.dumps(report)


class MachineCase(support.Repository):
    """Klasa MachineCase przygotowuje repozytorium z commitem, zastępnik brokera i zmienne gniazda, katalogu pracy i pliku raportu maszyny."""

    def setUp(self) -> None:
        super().setUp()
        self.work = os.path.join(self.directory.name, "machine")
        os.makedirs(self.work)
        self.socket = os.path.join(self.directory.name, "broker.sock")
        self.broker = SubstituteBroker(self.socket, self.work)
        threading.Thread(target=self.broker.serve_forever, daemon=True).start()
        self.addCleanup(self.broker.server_close)
        self.addCleanup(self.broker.shutdown)
        for patcher in (mock.patch.dict(os.environ, {machines.SOCKET_VARIABLE: self.socket}),
                        mock.patch.object(machines, "WORK_DIRECTORY", self.work),
                        mock.patch.object(machines, "REPORT_FILE", os.path.join(self.directory.name, "report.json"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def commit(self, files: dict[str, str]) -> None:
        """Zapisuje pliki i tworzy commit repozytorium."""
        for name, text in files.items():
            self.write(name, text)
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "c"], check=True)

    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        """Uruchamia polecenie danaco-git-test w wariancie vm i zwraca kod wyjścia, standardowe wyjście i standardowe wyjście błędów."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--path", self.root, "--variant", "vm", *argv])
        return code, out.getvalue(), err.getvalue()

    def operations(self) -> list[tuple[str, str]]:
        """Zwraca pary (operacja, strefa) żądań zastępnika w kolejności nadejścia."""
        return [(item["op"], item.get("strefa", "")) for item in self.broker.requests]


class MachineSessionTests(MachineCase):
    """Klasa MachineSessionTests sprawdza sesję jednej maszyny: kolejność operacji, archiwum i przebieg w maszynie z polem machine ustaleń."""

    def test_the_machine_runs_the_package_on_the_committed_tree_and_marks_findings(self) -> None:
        self.commit({"c.py": "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n"})
        code, out, _err = self.run_cli("--scope", "full", "--areas", "conflicts", "--json", "--no-run-log")
        self.assertEqual(code, 1)
        report = json.loads(out)
        findings = [item for result in report["results"] for item in result["findings"]]
        self.assertTrue(findings)
        self.assertEqual({item["machine"] for item in findings}, {"linux"})
        self.assertTrue(all(result["name"].startswith("linux: ") for result in report["results"]))
        self.assertEqual(self.operations(), [("start", "linux"), ("przeslij", "linux"), ("polecenie", "linux"), ("koniec", "linux")])
        self.assertEqual(self.broker.requests[0]["test"], {"project": os.path.basename(self.directory.name)})
        tracked = subprocess.run(["git", "-C", self.work, "ls-files"], capture_output=True, text=True, check=True).stdout.split()
        self.assertIn("c.py", tracked)
        self.assertFalse([name for name in tracked if name.startswith(machines.EXCLUDED_DIRECTORY)])
        self.assertFalse({item["path"] for item in findings} - {"c.py", "."})

    def test_the_archive_holds_the_commit_tree_and_the_package_code_without_bytecode(self) -> None:
        self.commit({"src/a.py": "X = 1\n"})
        self.write("uncommitted.py", "Y = 2\n")
        with tarfile.open(fileobj=io.BytesIO(machines.archive(self.root)), mode="r:gz") as archive:
            names = archive.getnames()
        self.assertIn("src/a.py", names)
        self.assertNotIn("uncommitted.py", names)
        self.assertIn(f"{machines.CODE_DIRECTORY}/danaco_git_test/cli.py", names)
        self.assertFalse([name for name in names if "__pycache__" in name])

    def test_output_without_a_report_ends_the_session_and_gives_missing(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        self.broker.canned["linux"] = "python3: command not found\n"
        code, out, _err = self.run_cli("--scope", "full", "--json", "--no-run-log", "--mode", "report")
        self.assertEqual(code, 0)
        results = json.loads(out)["results"]
        self.assertEqual([(result["status"], result["findings"][0]["rule"]) for result in results], [("missing", "environment.machine-unavailable")])
        self.assertIn("command not found", results[0]["findings"][0]["message"])
        self.assertEqual(self.operations()[-1], ("koniec", "linux"))


class UnavailableMachineTests(MachineCase):
    """Klasa UnavailableMachineTests sprawdza brak brokera i odmowę strefy: krok missing, niepowodzenie w trybie block i brak sesji do zakończenia."""

    def test_a_missing_broker_is_a_failure_and_never_a_pass(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        with mock.patch.dict(os.environ, {machines.SOCKET_VARIABLE: os.path.join(self.directory.name, "absent.sock")}):
            code, out, _err = self.run_cli("--scope", "full", "--json", "--no-run-log")
            self.assertFalse(tool_actions.machines.available())
        self.assertEqual(code, 1)
        self.assertEqual([result["status"] for result in json.loads(out)["results"]], ["missing"])

    def test_a_refused_pool_is_missing_without_further_operations(self) -> None:
        self.commit({".github/git-test.json": json.dumps({"platforms": ["linux", "android"]})})
        self.broker.refused_pools.add("android")
        self.broker.canned["linux"] = canned_report("conflict.marker")
        code, out, _err = self.run_cli("--scope", "full", "--json", "--no-run-log")
        self.assertEqual(code, 1)
        results = json.loads(out)["results"]
        self.assertEqual([(result["name"], result["status"]) for result in results], [("linux: znaczniki konfliktu", "fail"), ("android: maszyna", "missing")])
        self.assertEqual([op for op in self.operations() if op[1] == "android"], [("start", "android")])


class ParallelMachineTests(MachineCase):
    """Klasa ParallelMachineTests sprawdza równoległe maszyny planu: wyniki w kolejności pola platforms i jednostki dziennika przebiegu."""

    def test_machines_run_at_once_and_results_follow_the_plan_order(self) -> None:
        self.commit({".github/git-test.json": json.dumps({"platforms": ["windows-x64", "linux"]})})
        self.broker.canned.update({"windows": canned_report("conflict.marker"), "linux": canned_report("conflict.marker")})
        self.broker.delays.update({"windows": 0.6, "linux": 0.6})
        code, out, err = self.run_cli("--scope", "release", "--json")
        self.assertEqual(self.broker.peak_commands, 2)
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertEqual([result["name"].split(":")[0] for result in report["results"]], ["windows-x64", "linux"])
        run_id = re.search(r"przebieg (\S+) \(dziennik", err).group(1)
        state = runs.RunLog.open(run_id).state()
        self.assertEqual((state["units"]["total"], state["units"]["done"], sorted(state["done_units"])), (2, 2, ["linux", "windows-x64"]))


class MachineOptionTests(MachineCase):
    """Klasa MachineOptionTests sprawdza odrzucenie niedozwolonych opcji, zakresów i platform wariantu vm (kod wyjścia 2) oraz dostępność wariantu."""

    def test_fix_snapshot_follow_and_narrow_scopes_are_rejected(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        for argv in (["--fix"], ["--snapshot"], ["--follow-commits"], ["--scope", "changed"], ["--level", "pre-push"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli(*argv, "--no-run-log" if argv[0] in ("--fix", "--scope", "--level") else "--json")[0], 2)
        self.assertEqual(self.broker.requests, [])

    def test_an_unknown_platform_is_rejected(self) -> None:
        self.commit({".github/git-test.json": json.dumps({"platforms": ["solaris"]})})
        code, _out, err = self.run_cli("--scope", "full", "--no-run-log")
        self.assertEqual(code, 2)
        self.assertIn("solaris", err)

    def test_the_variant_is_available_with_the_broker_socket(self) -> None:
        tool_actions.require_variant("vm")
        self.assertTrue(machines.available())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
