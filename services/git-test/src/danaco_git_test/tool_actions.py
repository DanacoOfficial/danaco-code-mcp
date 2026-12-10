# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/tool_actions.py
# Responsibility:   Run actions of the GitTest tool: logged run in the calling process, background run, status, paged results, stop, resume and listing.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/run_session.py, danaco_git_test/run_commands.py, danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Akcje przebiegów dla narzędzia MCP GitTest.

Przebieg w tle zakłada dziennik w procesie wywołującym (identyfikator jest znany od razu), a polecenie `danaco-git-test --run-id ID` w osobnej sesji
procesów zapisuje do niego postęp; wyjście polecenia trafia do pliku `output.txt` dziennika. Wariant `fast` działa na tym hoście, wariant `vm`
w sesjach testowych brokera maszyn (gdy gniazdo brokera istnieje), a wariant `github` w uruchomieniach workflow `git-test.yml` (gdy repozytorium
ma workflow, włączone GitHub Actions i wypchnięty commit HEAD); warianty vm i github działają zawsze w tle. Niedostępny wariant to jawny błąd
`unavailable`, nigdy zaliczenie."""
from __future__ import annotations

import os
import subprocess
import sys

from danaco_git_test import engine, github_runner, machines, run_commands, run_session, runs, settings
from danaco_git_test.finding import SEVERITIES, severity_of
from danaco_git_test.report import Report, breakdown

VARIANTS = ("vm", "github")
REMOTE_VARIANTS = VARIANTS
DEFAULT_VARIANT = "vm"
ACTIONS = ("run", "status", "results", "stop", "resume", "list")
OUTPUT = "output.txt"
RESUMABLE = ("stopped", "lost", "error")
SOURCE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


class VariantUnavailable(RuntimeError):
    """Wyjątek VariantUnavailable oznacza wariant wykonania, którego warunki nie są spełnione na tym serwerze albo w repozytorium."""


def require_variant(variant: str, path: str = "") -> None:
    """Funkcja zgłasza VariantUnavailable dla wariantu bez spełnionych warunków (vm bez gniazda brokera, github bez warunków repozytorium `path`)."""
    if variant == "vm" and not machines.available():
        raise VariantUnavailable(f"wariant vm wymaga brokera maszyn z pakietami testowymi; gniazdo {machines.socket_path()} nie istnieje "
                                 f"(zmienna {machines.SOCKET_VARIABLE})")
    if variant == "github":
        problem = github_runner.available(engine.repository_root(path or os.getcwd()))
        if problem:
            raise VariantUnavailable(f"wariant github: {problem}")


def command_argv(path: str, mode: str, scope: str, areas: list[str]) -> list[str]:
    """Funkcja zwraca argumenty polecenia danaco-git-test odpowiadające polom narzędzia."""
    argv = ["--path", path, "--scope", scope, "--mode", mode]
    return argv + (["--areas", ",".join(areas)] if areas else [])


def run_logged(path: str, mode: str, scope: str, areas: list[str], current: settings.Settings, progress) -> tuple[Report, str]:
    """Funkcja wykonuje przebieg w procesie wywołującym z dziennikiem i zwraca raport oraz identyfikator przebiegu."""
    root = engine.repository_root(path)
    recorder = run_session.open_session(root, scope, scope, command_argv(root, mode, scope, areas), progress)
    try:
        report = engine.run(root, mode=mode, scope=scope, areas=areas or None, settings=current, recorder=recorder)
    except BaseException as error:
        run_session.fail_session(recorder, error)
        raise
    run_session.close_session(recorder, report, report.passed, {"passed": report.passed})
    return report, recorder.log.id


def start_background(argv: list[str], resume: str = "") -> str:
    """Funkcja uruchamia polecenie danaco-git-test w tle (osobna sesja procesów) i zwraca identyfikator przebiegu; `resume` wznawia istniejący przebieg."""
    if resume:
        log = runs.RunLog.open(resume)
        current = runs.summary(log.state())["status"]
        if current not in RESUMABLE:
            raise runs.RunError(f"przebieg {log.id} ma status {current}; wznowić można przebieg o statusie {', '.join(RESUMABLE)}")
        command = ["resume", log.id]
    else:
        log = runs.RunLog.create()
        log.write_state({"id": log.id, "status": "starting", "argv": argv, "started": runs.now()})
        command = [*argv, "--run-id", log.id]
    environment = settings.child_environment()
    environment["PYTHONPATH"] = os.pathsep.join(part for part in (SOURCE, environment.get("PYTHONPATH", "")) if part)
    with open(log.path(OUTPUT), "a", encoding="utf-8") as output:
        process = subprocess.Popen([sys.executable, "-m", "danaco_git_test.cli", *command], stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                   env=environment, start_new_session=True)
    if not resume:
        log.write_state({**log.state(), "pid": process.pid, "host": os.uname().nodename})
    log.event("background", pid=process.pid, command=command)
    return log.id


def _all_findings(log: runs.RunLog) -> tuple[dict, list[dict]]:
    """Funkcja zwraca raport przebiegu i jego ustalenia: z raportu końcowego albo zapisane do tej pory w `findings.jsonl`; brak poziomu ważności (dzienniki starszych wersji) uzupełnia z reguły."""
    report = log.report()
    found = [item for result in report.get("results", []) for item in result.get("findings", [])] if report.get("results") else log.findings()
    return report, [item if item.get("severity") else {**item, "severity": severity_of(str(item.get("rule", "")))} for item in found]


def status(run_id: str) -> dict:
    """Funkcja zwraca opis stanu przebiegu: liczniki, bieżący krok, jednostki niewykonane, ostatnie ustalenia i katalog dziennika.

    Pole `summary` podaje zestawienie ustaleń według poziomu ważności, obszaru i reguły."""
    log = runs.RunLog.open(run_id)
    _report, found = _all_findings(log)
    return {**run_commands.describe(log.state(), log.findings()), "run_id": log.id, "run_directory": log.directory, "summary": breakdown(found)}


def results(run_id: str, offset: int, limit: int, *, rule: str = "", area: str = "", severity: str = "") -> dict:
    """Funkcja zwraca stronę ustaleń przebiegu z polami `total`, `offset` i `next_offset`, uporządkowaną od ustaleń blokujących wydanie.

    Pola `rule` (przedrostek reguły), `area` i `severity` (poziom albo lista poziomów po przecinku) zawężają ustalenia, a pole `summary` podaje
    zestawienie wszystkich ustaleń przebiegu."""
    log = runs.RunLog.open(run_id)
    report, every = _all_findings(log)
    levels = {item.strip() for item in severity.split(",") if item.strip()}
    found = [item for item in every if (not rule or str(item.get("rule", "")).startswith(rule)) and (not area or item.get("area") == area)
             and (not levels or item.get("severity") in levels)]
    order = {name: index for index, name in enumerate(SEVERITIES)}
    found.sort(key=lambda item: order.get(item.get("severity", ""), len(order)))
    page = found[offset:offset + limit]
    following = offset + len(page)
    return {"run_id": log.id, "status": runs.summary(log.state())["status"], "partial": not report or bool(report.get("partial")), "total": len(found),
            "offset": offset, "next_offset": following if following < len(found) else None, "run_directory": log.directory, "summary": breakdown(every),
            "findings": page}


def stop(run_id: str) -> dict:
    """Funkcja zapisuje prośbę o zatrzymanie trwającego przebiegu i zwraca jego status."""
    log = runs.RunLog.open(run_id)
    current = runs.summary(log.state())["status"]
    if current in ("running", "starting"):
        log.request_stop()
        return {"run_id": log.id, "status": "stop-requested"}
    return {"run_id": log.id, "status": current}


def listing() -> list[dict]:
    """Funkcja zwraca skróty przebiegów od najnowszego."""
    rows = []
    for run_id in runs.list_ids():
        try:
            rows.append(runs.summary(runs.RunLog.open(run_id).state()))
        except runs.RunError:
            continue
    return rows

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
