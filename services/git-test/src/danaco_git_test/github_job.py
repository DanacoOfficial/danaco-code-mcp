# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/github_job.py
# Responsibility:   Step of the GitHub workflow of the github variant: runs danaco-git-test on one machine and publishes progress and findings as a check run.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/recorder.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Krok workflow wariantu github (`python -m danaco_git_test.github_job`), wykonywany w zadaniu GitHub na jednej maszynie.

Krok dopisuje `.danaco-git-test/` do `.git/info/exclude` (kod pakietu i pamięć podręczna nie są częścią sprawdzanego drzewa), zakłada przebieg
sprawdzenia `danaco/git-test (<maszyna>)` dla testowanego commita, uruchamia `danaco_git_test.cli` z dziennikiem przebiegu i co `INTERVAL_SECONDS`
aktualizuje przebieg sprawdzenia: tytuł i streszczenie to wiersz postępu, a pole `text` to JSON ze stanem (jednostki, testy, ustalenia według
reguł), który czyta host. Na końcu przebieg sprawdzenia dostaje wynik `success` albo `failure` i adnotacje z ustaleniami (po 50 w żądaniu),
a raport JSON trafia do pliku `--report` (artefakt workflow). Błąd API GitHub nie przerywa przebiegu; kod wyjścia jest kodem `danaco_git_test.cli`."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from danaco_git_test import runs, settings
from danaco_git_test.recorder import progress_line

CHECK_PREFIX = "danaco/git-test"
INTERVAL_SECONDS = 10.0
ANNOTATIONS_PER_REQUEST = 50
EXCLUDED_DIRECTORY = ".danaco-git-test/"
TITLE_LIMIT = 255


def check_name(machine: str) -> str:
    """Funkcja zwraca nazwę przebiegu sprawdzenia maszyny: `danaco/git-test (<maszyna>)`."""
    return f"{CHECK_PREFIX} ({machine})"


def gh_api(method: str, endpoint: str, body: dict | None = None) -> dict:
    """Funkcja wywołuje `gh api` z treścią JSON i zwraca odpowiedź; błąd wywołania zwraca pusty słownik i wypisuje powód na stderr."""
    command = ["gh", "api", "-X", method, endpoint] + (["--input", "-"] if body is not None else [])
    try:
        done = subprocess.run(command, input=json.dumps(body) if body is not None else None, capture_output=True, text=True, check=False,
                              env=settings.child_environment(), timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"danaco-git-test: gh api {endpoint}: {error}", file=sys.stderr)
        return {}
    if done.returncode != 0:
        print(f"danaco-git-test: gh api {endpoint}: {done.stderr.strip()[-300:]}", file=sys.stderr)
        return {}
    try:
        return json.loads(done.stdout or "{}")
    except ValueError:
        return {}


def exclude_package(root: str) -> None:
    """Dopisuje `.danaco-git-test/` do `.git/info/exclude` repozytorium `root`, gdy wpisu jeszcze nie ma."""
    path = os.path.join(root, ".git", "info", "exclude")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    if EXCLUDED_DIRECTORY not in existing.splitlines():
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(("" if not existing or existing.endswith("\n") else "\n") + EXCLUDED_DIRECTORY + "\n")


def progress_output(state: dict) -> dict:
    """Funkcja zwraca pole `output` przebiegu sprawdzenia: wiersz postępu jako tytuł i streszczenie oraz JSON stanu w polu `text`."""
    line = progress_line(state)
    data = {"units": state.get("units", {}), "tests": state.get("tests", {}), "findings": state.get("findings", {}), "current": state.get("current", {})}
    return {"title": line[:TITLE_LIMIT], "summary": line, "text": json.dumps(data, ensure_ascii=False)}


def annotations(report: dict) -> list[dict]:
    """Funkcja zwraca adnotacje przebiegu sprawdzenia z ustaleń raportu, które mają plik i wiersz."""
    found = []
    for result in report.get("results", []):
        for item in result.get("findings", []):
            if item.get("path") in ("", ".") or int(item.get("line") or 0) < 1:
                continue
            line = int(item["line"])
            found.append({"path": item["path"], "start_line": line, "end_line": max(line, int(item.get("end_line") or 0)), "annotation_level": "failure",
                          "title": item.get("rule", ""), "message": (item.get("message", "") + (f" Oczekiwane: {item['expected']}" if item.get("expected") else ""))[:4000]})
    return found


def read_report(path: str) -> dict:
    """Funkcja zwraca raport JSON z pliku `path` albo pusty raport, gdy plik nie zawiera JSON."""
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return {"results": []}


def build_parser() -> argparse.ArgumentParser:
    """Buduje parser argumentów kroku workflow."""
    parser = argparse.ArgumentParser(prog="danaco_git_test.github_job", description="Krok workflow wariantu github programu danaco-git-test.")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--scope", choices=("full", "release"), required=True)
    parser.add_argument("--machine", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--areas", default="")
    parser.add_argument("--report", required=True)
    parser.add_argument("--path", default=".")
    return parser


def finish_check(endpoint: str, code: int, state: dict, report: dict) -> None:
    """Kończy przebieg sprawdzenia wynikiem `success` albo `failure` i dopisuje adnotacje w żądaniach po `ANNOTATIONS_PER_REQUEST`."""
    items = annotations(report)
    output = progress_output(state)
    batches = [items[start:start + ANNOTATIONS_PER_REQUEST] for start in range(0, len(items), ANNOTATIONS_PER_REQUEST)] or [[]]
    for index, batch in enumerate(batches):
        body: dict = {"output": {**output, "annotations": batch}}
        if index == 0:
            body.update({"status": "completed", "conclusion": "success" if code == 0 else "failure"})
        gh_api("PATCH", endpoint, body)


def main(argv: list[str] | None = None) -> int:
    """Funkcja wykonuje krok workflow i zwraca kod wyjścia przebiegu `danaco_git_test.cli` (0 zaliczony, 1 niezaliczony, 2 błąd)."""
    arguments = build_parser().parse_args(argv)
    root = os.path.realpath(arguments.path)
    exclude_package(root)
    environment = settings.child_environment()
    environment[settings.EXECUTION_PLACE_VARIABLE] = "github"
    if arguments.machine == "android" and settings.read("ANDROID_HOME"):
        environment.setdefault(settings.PREFIX + "ANDROID_SDK", settings.read("ANDROID_HOME") or "")
    log = runs.RunLog.create()
    log.write_state({"id": log.id, "status": "starting", "started": runs.now()})
    repository = settings.read("GITHUB_REPOSITORY") or ""
    created = gh_api("POST", f"repos/{repository}/check-runs", {"name": check_name(arguments.machine), "head_sha": arguments.commit, "status": "in_progress",
                                                                 "external_id": arguments.run_id, "output": progress_output(log.state())})
    endpoint = f"repos/{repository}/check-runs/{created['id']}" if created.get("id") else ""
    command = [sys.executable, "-m", "danaco_git_test.cli", "--path", root, "--scope", arguments.scope, "--mode", "block", "--json", "--run-id", log.id]
    command += ["--areas", arguments.areas] if arguments.areas.strip() else []
    with open(arguments.report, "w", encoding="utf-8") as output:
        process = subprocess.Popen(command, stdout=output, env=environment)
        while True:
            try:
                code = process.wait(timeout=INTERVAL_SECONDS)
                break
            except subprocess.TimeoutExpired:
                if endpoint:
                    gh_api("PATCH", endpoint, {"output": progress_output(log.state())})
    if endpoint:
        finish_check(endpoint, code, log.state(), read_report(arguments.report))
    return code


if __name__ == "__main__":
    sys.exit(main())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
