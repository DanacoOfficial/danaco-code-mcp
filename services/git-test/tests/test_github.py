# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_github.py
# Responsibility:   Tests of the github variant against a substitute gh program: dispatch per machine, progress, reports, conditions, stop and resume, workflow, job step.
# Dependencies:     services/git-test/src/danaco_git_test/github_runner.py, services/git-test/src/danaco_git_test/github_job.py, services/git-test/src/danaco_git_test/github_workflow.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy wariantu github z zastępnikiem programu `gh` (skrypt w katalogu na początku PATH, stan w pliku JSON pod blokadą, dziennik wywołań).

Sprawdzane są: uruchomienie workflow dla każdej maszyny planu z wejściami przebiegu, postęp w dzienniku (`machine-progress`), raporty z artefaktów
z polem `machine` ustaleń, saldo minut, kroki missing przy niespełnionych warunkach (brak workflow, wyłączone Actions, niewypchnięty commit),
zatrzymanie anulujące uruchomienia i wznowienie wykonujące je ponownie, instalacja workflow i jego treść (tylko `workflow_dispatch`, wejścia
przez zmienne środowiska) oraz krok workflow `github_job` z przebiegiem sprawdzenia, adnotacjami i raportem."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
SOURCE = os.path.join(os.path.dirname(HERE), "src")
sys.dont_write_bytecode = True
import support  # noqa: E402
from danaco_git_test import cli, github_job, github_runner, github_workflow, runs  # noqa: E402

SUBSTITUTE_GH = r'''
import fcntl, json, os, sys

STATE, LOG = os.environ["FAKE_GH_STATE"], os.environ["FAKE_GH_LOG"]
argv = sys.argv[1:]
body = sys.stdin.read() if "--input" in argv else ""
with open(STATE + ".lock", "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    state = json.load(open(STATE))
    with open(LOG, "a") as log:
        log.write(json.dumps({"argv": argv, "body": json.loads(body) if body else None}) + "\n")
    out, code = "", 0
    repo = state["repo"]
    def option(name):
        return argv[argv.index(name) + 1] if name in argv else ""
    if argv[:2] == ["repo", "view"]:
        out, code = (repo, 0) if repo else ("", 1)
    elif argv[:2] == ["release", "view"]:
        out = state["release"]
    elif argv[:2] == ["workflow", "run"]:
        inputs = dict(item.split("=", 1) for item in [argv[i + 1] for i, a in enumerate(argv) if a == "-f"])
        number = 100 + len(state["runs"])
        state["runs"].append({"databaseId": number, "displayTitle": f"git-test {inputs['run_id']} {inputs['machine']}", "machine": inputs["machine"],
                              "inputs": inputs, "polls": 0, "status": "queued", "conclusion": ""})
    elif argv[:2] == ["run", "list"]:
        out = json.dumps([{"databaseId": r["databaseId"], "displayTitle": r["displayTitle"]} for r in state["runs"]])
    elif argv[:2] in (["run", "view"], ["run", "cancel"], ["run", "download"]):
        run = [r for r in state["runs"] if r["databaseId"] == int(argv[2])][0]
        if argv[1] == "cancel":
            run.update(status="completed", conclusion="cancelled")
            state["cancelled"].append(run["databaseId"])
        elif argv[1] == "view":
            run["polls"] += 1
            if run["status"] != "completed" and run["polls"] >= state["polls_until_done"]:
                run.update(status="completed", conclusion=state["conclusion"])
            out = json.dumps({"status": run["status"], "conclusion": run["conclusion"]})
        elif run["machine"] in state["reports"]:
            directory = option("-D")
            with open(os.path.join(directory, "git-test-report.json"), "w") as report:
                json.dump(state["reports"][run["machine"]], report)
        else:
            out, code = "no artifact", 1
    elif argv[0] == "api" and "-X" in argv:
        out = json.dumps({"id": 77} if option("-X") == "POST" else {})
    elif argv[0] == "api" and argv[1].endswith("/actions/permissions"):
        out = json.dumps({"enabled": state["actions"]})
    elif argv[0] == "api" and "/check-runs?" in argv[1]:
        out = json.dumps({"check_runs": [{"output": {"text": json.dumps({"units": {"done": 3, "total": 9}})}}]})
    elif argv[0] == "api" and "/commits/" in argv[1]:
        out, code = (argv[1].rsplit("/", 1)[1], 0) if state["pushed"] else ("HTTP 422: No commit found", 1)
    elif argv[0] == "api" and argv[1].endswith("/settings/billing/actions"):
        out = json.dumps(state["minutes"])
    else:
        out, code = "unknown command " + " ".join(argv), 1
    json.dump(state, open(STATE, "w"))
(sys.stdout if code == 0 else sys.stderr).write(out + ("\n" if out else ""))
sys.exit(code)
'''


def report(rule: str) -> dict:
    """Zwraca raport artefaktu z jednym niezaliczonym krokiem obszaru conflicts i jednym ustaleniem reguły `rule` w pliku c.py."""
    finding = {"rule": rule, "path": "c.py", "line": 2, "column": 1, "message": "znacznik konfliktu", "expected": "", "area": "conflicts", "ecosystem": "",
               "fix_applied": False, "reproduction": "", "stack": []}
    return {"results": [{"area": "conflicts", "name": "znaczniki konfliktu", "status": "fail", "seconds": 0.2, "detail": [], "findings": [finding]}]}


class GithubCase(support.Repository):
    """Klasa GithubCase przygotowuje repozytorium z commitem, zastępnik programu gh na początku PATH i krótki odstęp odpytywania."""

    def setUp(self) -> None:
        super().setUp()
        bin_directory = os.path.join(self.directory.name, "bin")
        os.makedirs(bin_directory)
        with open(os.path.join(bin_directory, "gh"), "w", encoding="utf-8") as stream:
            stream.write(f"#!{sys.executable}\n{SUBSTITUTE_GH}")
        os.chmod(os.path.join(bin_directory, "gh"), 0o755)
        self.state_path = os.path.join(self.directory.name, "gh-state.json")
        self.log_path = os.path.join(self.directory.name, "gh-log.jsonl")
        self.set_state(repo="DanacoOfficial/sample", release="v1.2.3", runs=[], cancelled=[], polls_until_done=2, conclusion="failure",
                       reports={"linux": report("conflict.marker"), "windows-arm64": report("conflict.marker")}, actions=True, pushed=True,
                       minutes={"total_minutes_used": 120, "included_minutes": 3000})
        environment = {"PATH": bin_directory + os.pathsep + os.environ.get("PATH", ""), "FAKE_GH_STATE": self.state_path, "FAKE_GH_LOG": self.log_path}
        for patcher in (mock.patch.dict(os.environ, environment), mock.patch.object(github_runner, "POLL_SECONDS", 0.02)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def set_state(self, **values: object) -> None:
        """Zapisuje pola stanu zastępnika gh (pozostałe pola bez zmian)."""
        state = self.state() if os.path.exists(self.state_path) else {}
        temporary = self.state_path + ".new"
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump({**state, **values}, stream)
        os.replace(temporary, self.state_path)

    def state(self) -> dict:
        """Zwraca stan zastępnika gh."""
        with open(self.state_path, encoding="utf-8") as stream:
            return json.load(stream)

    def calls(self) -> list[dict]:
        """Zwraca wywołania zastępnika gh w kolejności."""
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path, encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]

    def commit(self, files: dict[str, str], workflow: bool = True) -> str:
        """Zapisuje pliki (z workflow wariantu, gdy `workflow`), tworzy commit i zwraca jego SHA."""
        if workflow:
            github_workflow.install(self.root)
        for name, text in files.items():
            self.write(name, text)
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "c"], check=True)
        return subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    def prepared_log(self) -> runs.RunLog:
        """Zakłada dziennik przebiegu ze stanem starting, jak przebieg w tle narzędzia GitTest, i zwraca go."""
        log = runs.RunLog.create()
        log.write_state({"id": log.id, "status": "starting", "started": runs.now()})
        return log

    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        """Uruchamia danaco-git-test w wariancie github i zwraca kod wyjścia, standardowe wyjście i standardowe wyjście błędów."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--path", self.root, "--variant", "github", *argv])
        return code, out.getvalue(), err.getvalue()


class GithubRunTests(GithubCase):
    """Klasa GithubRunTests sprawdza przebieg na maszynach GitHub: uruchomienia z wejściami, postęp w dzienniku, scalony raport i saldo minut."""

    def test_every_machine_gets_a_dispatch_and_the_reports_are_merged(self) -> None:
        commit = self.commit({".github/git-test.json": json.dumps({"platforms": ["linux", "windows-arm64"]})})
        log = self.prepared_log()
        code, out, err = self.run_cli("--scope", "full", "--json", "--run-id", log.id)
        self.assertEqual(code, 1)
        results = json.loads(out)["results"]
        self.assertEqual([(result["name"], result["findings"][0]["machine"]) for result in results],
                         [("linux: znaczniki konfliktu", "linux"), ("windows-arm64: znaczniki konfliktu", "windows-arm64")])
        dispatched = sorted((item["inputs"]["machine"], item["inputs"]["commit"], item["inputs"]["scope"], item["inputs"]["run_id"], item["inputs"]["code_ref"])
                            for item in self.state()["runs"])
        self.assertEqual(dispatched, [("linux", commit, "full", log.id, "v1.2.3"), ("windows-arm64", commit, "full", log.id, "v1.2.3")])
        progress = [event for event in log.events() if event.get("kind") == "machine-progress"]
        self.assertTrue(progress)
        self.assertEqual(progress[0]["units"], {"done": 3, "total": 9})
        self.assertIn("minuty GitHub Actions organizacji DanacoOfficial: użyte 120 z 3000", err)

    def test_a_run_without_an_artifact_is_missing(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        self.set_state(reports={})
        code, out, _err = self.run_cli("--scope", "full", "--json", "--no-run-log")
        self.assertEqual(code, 1)
        result = json.loads(out)["results"][0]
        self.assertEqual((result["status"], result["findings"][0]["rule"]), ("missing", "environment.machine-unavailable"))
        self.assertIn("no artifact", result["findings"][0]["message"])


class GithubConditionTests(GithubCase):
    """Klasa GithubConditionTests sprawdza niespełnione warunki: krok missing każdej maszyny planu i brak uruchomień workflow."""

    def assert_missing(self, expected: str) -> None:
        """Uruchamia przebieg i sprawdza krok missing z komunikatem `expected` oraz brak wywołania `gh workflow run`."""
        code, out, _err = self.run_cli("--scope", "release", "--json", "--no-run-log")
        self.assertEqual(code, 1)
        results = json.loads(out)["results"]
        self.assertEqual([result["status"] for result in results], ["missing"])
        self.assertIn(expected, results[0]["findings"][0]["message"])
        self.assertFalse([call for call in self.calls() if call["argv"][:2] == ["workflow", "run"]])

    def test_no_workflow_in_the_commit(self) -> None:
        self.commit({"a.py": "X = 1\n"}, workflow=False)
        self.assert_missing("danaco-git-test github install")

    def test_actions_disabled(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        self.set_state(actions=False)
        self.assert_missing("GitHub Actions jest wyłączone")

    def test_commit_not_pushed(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        self.set_state(pushed=False)
        self.assert_missing("musi być wypchnięty")

    def test_no_github_repository(self) -> None:
        self.commit({"a.py": "X = 1\n"})
        self.set_state(repo="")
        self.assert_missing("gh repo")


class GithubStopTests(GithubCase):
    """Klasa GithubStopTests sprawdza zatrzymanie anulujące uruchomienia (maszyny niewykonane) i wznowienie, które uruchamia je ponownie."""

    def test_stop_cancels_the_runs_and_resume_dispatches_them_again(self) -> None:
        self.commit({".github/git-test.json": json.dumps({"platforms": ["linux", "windows-arm64"]})})
        self.set_state(polls_until_done=100000)
        log = self.prepared_log()
        codes: list[int] = []
        worker = threading.Thread(target=lambda: codes.append(self.run_cli("--scope", "full", "--run-id", log.id)[0]))
        worker.start()
        deadline = time.monotonic() + 30
        while len(self.state()["runs"]) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        log.request_stop()
        worker.join(60)
        self.assertEqual(codes, [cli.STOPPED_EXIT_CODE])
        self.assertEqual(sorted(self.state()["cancelled"]), [100, 101])
        self.assertEqual(sorted(log.state()["units"]["pending"]), ["linux", "windows-arm64"])
        self.set_state(polls_until_done=1)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            resumed = cli.main(["resume", log.id])
        self.assertEqual(resumed, 1)
        self.assertEqual(len(self.state()["runs"]), 4)
        self.assertEqual(sorted(log.state()["done_units"]), ["linux", "windows-arm64"])


class WorkflowTests(GithubCase):
    """Klasa WorkflowTests sprawdza instalację workflow i jego treść: tylko ręczne uruchomienie, wejścia przez zmienne środowiska."""

    def test_install_writes_once_and_refuses_a_different_file_without_force(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["github", "install", "--path", self.root]), 0)
            self.assertEqual(cli.main(["github", "install", "--path", self.root]), 0)
            with open(os.path.join(self.root, github_workflow.PATH), "a", encoding="utf-8") as stream:
                stream.write("# zmiana\n")
            self.assertEqual(cli.main(["github", "install", "--path", self.root]), 2)
            self.assertEqual(cli.main(["github", "install", "--path", self.root, "--force"]), 0)
        self.assertEqual(self.read(github_workflow.PATH), github_workflow.WORKFLOW)

    def test_the_workflow_is_manual_and_passes_inputs_through_the_environment(self) -> None:
        text = github_workflow.WORKFLOW
        self.assertIn("workflow_dispatch:", text)
        for trigger in ("push:", "pull_request", "schedule:"):
            self.assertNotIn(trigger, text)
        run_lines = [line for line in text.splitlines() if line.strip().startswith("run:")]
        self.assertEqual(len(run_lines), 1)
        self.assertNotIn("${{", run_lines[0])
        for machine, runner in github_workflow.RUNNERS.items():
            self.assertIn(f'"{machine}":"{runner}"', text)
        try:
            import yaml  # type: ignore[import-untyped]
        except ImportError:
            return
        document = yaml.safe_load(text)
        self.assertEqual(sorted(document[True]["workflow_dispatch"]["inputs"]), ["areas", "code_ref", "commit", "machine", "run_id", "scope"])
        self.assertEqual(document["permissions"], {"contents": "read", "checks": "write"})


class GithubJobTests(GithubCase):
    """Klasa GithubJobTests sprawdza krok workflow: wykluczenie katalogu pakietu, przebieg sprawdzenia z wynikiem i adnotacjami oraz raport."""

    def test_the_job_runs_the_package_and_publishes_the_check_run(self) -> None:
        commit = self.commit({"c.py": "X = 1\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n"}, workflow=False)
        report_path = os.path.join(self.directory.name, "report.json")
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "DanacoOfficial/sample", "PYTHONPATH": SOURCE}), \
                mock.patch.object(github_job, "INTERVAL_SECONDS", 0.05), contextlib.redirect_stderr(io.StringIO()):
            code = github_job.main(["--commit", commit, "--scope", "full", "--machine", "linux", "--run-id", "r1", "--areas", "conflicts",
                                    "--report", report_path, "--path", self.root])
        self.assertEqual(code, 1)
        with open(report_path, encoding="utf-8") as stream:
            findings = [item for result in json.load(stream)["results"] for item in result["findings"]]
        self.assertIn("c.py", {item["path"] for item in findings})
        self.assertIn(".danaco-git-test/", self.read(".git/info/exclude").splitlines())
        bodies = [(call["argv"][2], call["argv"][3], call["body"]) for call in self.calls() if call["argv"][:2] == ["api", "-X"]]
        self.assertEqual(bodies[0][:2], ("POST", "repos/DanacoOfficial/sample/check-runs"))
        self.assertEqual((bodies[0][2]["name"], bodies[0][2]["head_sha"], bodies[0][2]["external_id"]), ("danaco/git-test (linux)", commit, "r1"))
        final = [body for method, endpoint, body in bodies if method == "PATCH" and body.get("status") == "completed"]
        self.assertEqual(len(final), 1)
        self.assertEqual(final[0]["conclusion"], "failure")
        self.assertIn("c.py", {item["path"] for item in final[0]["output"]["annotations"]})
        self.assertTrue(all(endpoint == "repos/DanacoOfficial/sample/check-runs/77" for method, endpoint, _ in bodies if method == "PATCH"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
