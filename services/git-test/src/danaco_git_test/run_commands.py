# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/run_commands.py
# Responsibility:   Run control subcommands of danaco-git-test: runs, status, watch, results, stop and resume read and steer the run logs.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/recorder.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Polecenia sterowania przebiegami (pierwszy argument polecenia `danaco-git-test`):

- `runs` wypisuje przebiegi od najnowszego (identyfikator, status, poziom, jednostki wykonane z wszystkich, ustalenia, czas);
- `status [ID]` podaje stan przebiegu (domyślnie najnowszego) z bieżącym krokiem i ostatnimi ustaleniami;
- `watch [ID]` wypisuje wiersz postępu co `--interval` sekund do końca przebiegu;
- `results ID` wypisuje ustalenia (raport końcowy albo, z `--partial` i w trakcie przebiegu, ustalenia zapisane do tej pory);
- `stop ID` zapisuje prośbę o zatrzymanie: przebieg kończy bieżącą jednostkę, zapisuje raport częściowy i status `stopped`;
- `resume ID` wznawia zatrzymany albo przerwany przebieg i wykonuje tylko jednostki niewykonane, gdy wejście (commit i zmiany) się nie zmieniło.

Każde polecenie przyjmuje `--json`. Kody wyjścia: 0 powodzenie, 1 przebieg niezaliczony (resume), 2 błąd wywołania albo nieznany przebieg."""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable

from danaco_git_test import runs
from danaco_git_test.finding import SEVERITIES, severity_of
from danaco_git_test.recorder import progress_line

COMMANDS = ("runs", "status", "watch", "results", "stop", "resume")
RECENT_FINDINGS = 10


def build_parser() -> argparse.ArgumentParser:
    """Buduje parser poleceń sterowania przebiegami."""
    parser = argparse.ArgumentParser(prog="danaco-git-test", description="Sterowanie przebiegami danaco-git-test.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, needs_id in (("runs", None), ("status", False), ("watch", False), ("results", True), ("stop", True), ("resume", True)):
        command = sub.add_parser(name)
        if needs_id is not None:
            command.add_argument("run_id", nargs=None if needs_id else "?", default="")
        command.add_argument("--json", action="store_true", help="wynik w formacie JSON")
        if name == "watch":
            command.add_argument("--interval", type=float, default=2.0, help="odstęp odczytu stanu w sekundach (domyślnie 2)")
        if name == "results":
            command.add_argument("--partial", action="store_true", help="ustalenia zapisane do tej pory, także w trakcie przebiegu")
        if name == "resume":
            command.add_argument("--progress", action="store_true", help="wiersz postępu na stderr")
    return parser


def _emit(data: object, as_json: bool, text: str) -> None:
    """Wypisuje dane jako JSON albo tekst."""
    print(json.dumps(data, ensure_ascii=False, indent=2) if as_json else text)


def command_runs(arguments: argparse.Namespace) -> int:
    """Wypisuje przebiegi od najnowszego."""
    rows = []
    for run_id in runs.list_ids():
        try:
            rows.append(runs.summary(runs.RunLog.open(run_id).state()))
        except runs.RunError:
            continue
    text = "\n".join(f"{row['id']}  {row['status']:8} {row['label']:10} {row['commit']}  jednostki {row['units']}, ustalenia {row['findings']}, {row['elapsed']:.0f} s"
                     for row in rows) or "brak przebiegów"
    _emit(rows, arguments.json, text)
    return 0


def describe(state: dict, findings: list[dict]) -> dict:
    """Funkcja zwraca opis stanu przebiegu: skrót, bieżący krok, testy, jednostki niewykonane, ustalenia według reguł i ostatnie ustalenia."""
    return {**runs.summary(state), "current": state.get("current", {}), "tests": state.get("tests", {}), "pending": state.get("units", {}).get("pending", []),
            "failed_units": state.get("units", {}).get("failed", 0), "by_rule": state.get("findings", {}).get("by_rule", {}),
            "recent": [f"[{item['rule']}] {item['path']}:{item['line']}: {item['message']}" for item in findings[-RECENT_FINDINGS:]]}


def command_status(arguments: argparse.Namespace) -> int:
    """Wypisuje stan przebiegu z bieżącym krokiem, jednostkami niewykonanymi i ostatnimi ustaleniami."""
    log = runs.RunLog.open(arguments.run_id)
    data = describe(log.state(), log.findings())
    lines = [progress_line(log.state()), f"status {data['status']}, commit {data['commit']}, korzeń {data['root']}, dziennik {log.directory}"]
    severities: dict[str, int] = {}
    for item in log.findings():
        level = item.get("severity") or severity_of(str(item.get("rule", "")))
        severities[level] = severities.get(level, 0) + 1
    data["by_severity"], data["run_directory"] = severities, log.directory
    if severities:
        lines.append("ustalenia według ważności: " + ", ".join(f"{level}={severities[level]}" for level in SEVERITIES if level in severities))
    if data["tests"].get("failed_names"):
        lines.append("niezaliczone testy: " + ", ".join(data["tests"]["failed_names"]))
    if data["pending"]:
        lines.append("niewykonane: " + ", ".join(data["pending"]))
    if data["by_rule"]:
        lines.append("ustalenia według reguł: " + ", ".join(f"{rule}={count}" for rule, count in data["by_rule"].items()))
    lines.extend("  " + row for row in data["recent"])
    _emit(data, arguments.json, "\n".join(lines))
    return 0


def command_watch(arguments: argparse.Namespace, sleep: Callable[[float], None] = time.sleep) -> int:
    """Wypisuje wiersz postępu co `--interval` sekund do zakończenia przebiegu albo utraty jego procesu."""
    log = runs.RunLog.open(arguments.run_id)
    previous = ""
    while True:
        state = log.state()
        line = progress_line(state)
        if line != previous:
            _emit(runs.summary(state), arguments.json, line)
            previous = line
        status = runs.summary(state)["status"]
        if status != "running":
            print(f"przebieg {log.id}: {status}")
            return 0
        sleep(max(arguments.interval, 0.2))


def command_results(arguments: argparse.Namespace) -> int:
    """Wypisuje ustalenia przebiegu: z raportu końcowego, a z `--partial` albo bez raportu te zapisane do tej pory."""
    log = runs.RunLog.open(arguments.run_id)
    report = log.report()
    if report and not arguments.partial:
        found = [item for result in report.get("results", []) for item in result.get("findings", [])]
    else:
        found = log.findings()
    text = "\n".join(f"[{item['rule']}] {item['path']}:{item['line']}:{item['column']}: {item['message']}" for item in found) or "brak ustaleń"
    _emit(found, arguments.json, text)
    return 0


def command_stop(arguments: argparse.Namespace) -> int:
    """Zapisuje prośbę o zatrzymanie przebiegu; zakończonego przebiegu nie zmienia."""
    log = runs.RunLog.open(arguments.run_id)
    status = runs.summary(log.state())["status"]
    if status != "running":
        _emit({"id": log.id, "status": status}, arguments.json, f"przebieg {log.id} nie trwa (status {status}); nic nie zatrzymano")
        return 0
    log.request_stop()
    _emit({"id": log.id, "status": "stop-requested"}, arguments.json, f"przebieg {log.id}: prośba o zatrzymanie zapisana; bieżąca jednostka zostanie dokończona")
    return 0


def command_resume(arguments: argparse.Namespace) -> int:
    """Wznawia przebieg z argumentami zapisanymi w dzienniku; trwającego przebiegu nie wznawia."""
    from danaco_git_test import cli  # noqa: PLC0415 - polecenie główne importuje ten moduł, więc import jest odroczony
    log = runs.RunLog.open(arguments.run_id)
    state = log.state()
    status = runs.summary(state)["status"]
    if status in ("running", "passed", "failed"):
        print(f"danaco-git-test: przebieg {log.id} ma status {status}; wznowić można przebieg zatrzymany, przerwany albo utracony", file=sys.stderr)
        return 2
    argv = [item for item in state.get("argv", []) if item != "--progress"] + (["--progress"] if arguments.progress else [])
    return cli.main(argv, resume=log)


HANDLERS = {"runs": command_runs, "status": command_status, "watch": command_watch, "results": command_results, "stop": command_stop, "resume": command_resume}


def main(argv: list[str]) -> int:
    """Funkcja wykonuje polecenie sterowania i zwraca kod wyjścia; nieznany przebieg albo uszkodzony dziennik daje kod 2."""
    arguments = build_parser().parse_args(argv)
    try:
        return HANDLERS[arguments.command](arguments)
    except runs.RunError as error:
        print(f"danaco-git-test: {error}", file=sys.stderr)
        return 2

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
