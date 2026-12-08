# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/github_runner.py
# Responsibility:   The github variant on the host: dispatches the git-test workflow per machine, reads progress from check runs, cancels on stop and reads reports.
# Dependencies:     danaco_git_test/machines.py, danaco_git_test/github_workflow.py, danaco_git_test/github_job.py, danaco_git_test/scheduler.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wariant `github` na hoście (program `gh` z uwierzytelnieniem konta). Każda platforma z pola `platforms` pliku `.github/git-test.json` jest
jednostką dziennika przebiegu i osobnym uruchomieniem workflow `git-test.yml` (`gh workflow run` z wejściami `commit`, `scope`, `machine`,
`run_id`, `areas` i `code_ref`); uruchomienia działają naraz.

Warunki: workflow w repozytorium (`danaco-git-test github install`), GitHub Actions włączone, testowany commit wypchnięty. Niespełniony warunek
daje krok `missing` z ustaleniem `environment.machine-unavailable`, nigdy zaliczenie. Postęp: co `POLL_SECONDS` stan uruchomienia (`gh run view`)
i przebieg sprawdzenia `danaco/git-test (<maszyna>)` (pole `text` z JSON stanu) trafiają do dziennika jako zdarzenie `machine-progress`.
Zatrzymanie przebiegu anuluje uruchomienie (`gh run cancel`), a maszyna zostaje niewykonana, więc `resume` uruchamia ją ponownie. Po końcu
uruchomienia raport pochodzi z artefaktu `git-test-<maszyna>`. Saldo minut Actions organizacji jest wypisywane przed startem, gdy API je podaje."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from danaco_git_test import github_job, github_workflow, machines, settings
from danaco_git_test.finding import AreaResult
from danaco_git_test.scheduler import UnitInterrupted

if TYPE_CHECKING:
    from danaco_git_test.recorder import Recorder

POLL_SECONDS = 10.0
FIND_SECONDS = 180.0
RUN_SECONDS = 6 * 3600.0
CODE_REF_VARIABLE = settings.PREFIX + "GITHUB_CODE_REF"
GITHUB_EXPECTED = "workflow git-test.yml w repozytorium (danaco-git-test github install), włączone GitHub Actions i wypchnięty commit albo inna lista w polu platforms"


class GithubError(Exception):
    """Wyjątek GithubError opisuje nieudane wywołanie `gh` albo niespełniony warunek wariantu github."""


def gh(arguments: list[str], cwd: str | None = None) -> str:
    """Funkcja wykonuje `gh` z argumentami i zwraca standardowe wyjście; brak programu albo kod różny od 0 to GithubError z komunikatem `gh`."""
    try:
        done = subprocess.run(["gh", *arguments], cwd=cwd, capture_output=True, text=True, check=False, env=settings.child_environment(), timeout=120)
    except FileNotFoundError:
        raise GithubError("program gh nie jest zainstalowany") from None
    except subprocess.TimeoutExpired:
        raise GithubError(f"gh {' '.join(arguments[:2])}: przekroczony limit czasu 120 s") from None
    if done.returncode != 0:
        raise GithubError(f"gh {' '.join(arguments[:2])}: {done.stderr.strip()[-300:] or 'kod ' + str(done.returncode)}")
    return done.stdout


def gh_json(arguments: list[str], cwd: str | None = None) -> object:
    """Funkcja wykonuje `gh` i zwraca wyjście odczytane jako JSON; wyjście spoza JSON to GithubError."""
    text = gh(arguments, cwd)
    try:
        return json.loads(text or "null")
    except ValueError:
        raise GithubError(f"gh {' '.join(arguments[:2])}: odpowiedź nie jest JSON") from None


def _git(root: str, *arguments: str) -> str:
    """Zwraca wyjście polecenia git w repozytorium `root` bez końcowych białych znaków (pusty tekst przy błędzie)."""
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=settings.child_environment())
    return done.stdout.strip() if done.returncode == 0 else ""


class Target:
    """Klasa Target opisuje repozytorium GitHub przebiegu: nazwę `organizacja/repozytorium`, gałąź z workflow, testowany commit i tag pakietu."""

    def __init__(self, root: str) -> None:
        """Ustala repozytorium, gałąź i commit HEAD repozytorium `root`; brak repozytorium GitHub to GithubError."""
        self.root = root
        self.name = gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], cwd=root).strip()
        self.branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
        self.commit = _git(root, "rev-parse", "HEAD")
        self.code_ref = ""

    def problem(self) -> str:
        """Zwraca opis niespełnionego warunku wariantu github albo pusty tekst, gdy wariant może działać."""
        if not _git(self.root, "cat-file", "-t", f"HEAD:{github_workflow.PATH}"):
            return f"brak pliku {github_workflow.PATH} w commicie HEAD; instalacja: danaco-git-test github install"
        try:
            permissions = gh_json(["api", f"repos/{self.name}/actions/permissions"])
            if not isinstance(permissions, dict) or not permissions.get("enabled"):
                return f"GitHub Actions jest wyłączone w repozytorium {self.name}"
            gh(["api", f"repos/{self.name}/commits/{self.commit}", "-q", ".sha"])
        except GithubError as error:
            return f"repozytorium {self.name}: {error} (commit {self.commit[:12]} musi być wypchnięty)"
        return ""

    def resolve_code_ref(self) -> str:
        """Zwraca tag pakietu: zmienna `DANACO_CODE_MCP_GIT_TEST_GITHUB_CODE_REF` albo najnowsze wydanie repozytorium danaco-code-mcp."""
        self.code_ref = (settings.read(CODE_REF_VARIABLE) or "").strip() or gh(
            ["release", "view", "--repo", github_workflow.CODE_REPOSITORY, "--json", "tagName", "-q", ".tagName"]).strip()
        return self.code_ref


def minutes_line(organization: str) -> str:
    """Funkcja zwraca wiersz salda minut Actions organizacji `organization` albo pusty tekst, gdy API go nie podaje."""
    try:
        data = gh_json(["api", f"orgs/{organization}/settings/billing/actions"])
    except GithubError:
        return ""
    if not isinstance(data, dict) or "total_minutes_used" not in data:
        return ""
    included = data.get("included_minutes")
    return f"minuty GitHub Actions organizacji {organization}: użyte {data['total_minutes_used']}" + (f" z {included} w planie" if included else "")


def run_ids(target: Target, title: str) -> set[int]:
    """Funkcja zwraca identyfikatory uruchomień workflow o nazwie `title` (100 najnowszych uruchomień workflow)."""
    listed = gh_json(["run", "list", "--repo", target.name, "--workflow", os.path.basename(github_workflow.PATH), "--json", "databaseId,displayTitle",
                      "--limit", "100"])
    return {int(item["databaseId"]) for item in (listed if isinstance(listed, list) else []) if item.get("displayTitle") == title}


def find_run(target: Target, title: str, known: set[int], deadline: float) -> int:
    """Funkcja zwraca identyfikator nowego uruchomienia o nazwie `title` (spoza `known`, na przykład sprzed wznowienia), czekając do chwili `deadline`."""
    while True:
        found = run_ids(target, title) - known
        if found:
            return max(found)
        if time.monotonic() >= deadline:
            raise GithubError(f"uruchomienie {title!r} nie pojawiło się w ciągu {FIND_SECONDS:.0f} s")
        time.sleep(POLL_SECONDS)


def check_progress(target: Target, machine: str) -> dict:
    """Funkcja zwraca stan przebiegu z pola `text` przebiegu sprawdzenia maszyny dla testowanego commita albo pusty słownik."""
    try:
        data = gh_json(["api", f"repos/{target.name}/commits/{target.commit}/check-runs?check_name={github_job.check_name(machine).replace(' ', '%20')}"])
    except GithubError:
        return {}
    runs_found = data.get("check_runs", []) if isinstance(data, dict) else []
    try:
        return json.loads(((runs_found[0].get("output") or {}).get("text")) or "{}") if runs_found else {}
    except ValueError:
        return {}


def download_report(target: Target, run_id: int, machine: str) -> dict:
    """Funkcja pobiera artefakt `git-test-<maszyna>` uruchomienia i zwraca raport JSON; brak artefaktu albo raportu to GithubError."""
    with tempfile.TemporaryDirectory(prefix="git-test-github-") as directory:
        gh(["run", "download", str(run_id), "--repo", target.name, "-n", github_workflow.ARTIFACT_PREFIX + machine, "-D", directory])
        try:
            with open(os.path.join(directory, github_workflow.REPORT_NAME), encoding="utf-8") as stream:
                return json.load(stream)
        except (OSError, ValueError) as error:
            raise GithubError(f"artefakt {github_workflow.ARTIFACT_PREFIX}{machine} bez raportu JSON: {error}") from None


def wait_for_run(target: Target, run_id: int, machine: str, should_stop: Callable[[], bool], on_progress: Callable[[str, dict], None]) -> str:
    """Funkcja czeka na koniec uruchomienia i zwraca jego wynik (`conclusion`); prośba o zatrzymanie anuluje uruchomienie i zgłasza UnitInterrupted."""
    deadline = time.monotonic() + RUN_SECONDS
    while True:
        if should_stop():
            gh(["run", "cancel", str(run_id), "--repo", target.name])
            raise UnitInterrupted(f"uruchomienie {run_id} maszyny {machine} anulowane na prośbę o zatrzymanie")
        view = gh_json(["run", "view", str(run_id), "--repo", target.name, "--json", "status,conclusion"])
        view = view if isinstance(view, dict) else {}
        on_progress(machine, {"github_run": run_id, "status": view.get("status", ""), **check_progress(target, machine)})
        if view.get("status") == "completed":
            return str(view.get("conclusion") or "")
        if time.monotonic() >= deadline:
            raise GithubError(f"uruchomienie {run_id} trwa dłużej niż {RUN_SECONDS:.0f} s")
        time.sleep(POLL_SECONDS)


def run_machine(machine: machines.Machine, target: Target, scope: str, areas: list[str] | None, run_id: str, should_stop: Callable[[], bool],
                on_progress: Callable[[str, dict], None]) -> list[AreaResult]:
    """Funkcja wykonuje przebieg maszyny w uruchomieniu workflow i zwraca wyniki kroków z polem `machine` ustaleń; błąd GitHub daje krok missing."""
    started = time.monotonic()
    title = f"git-test {run_id} {machine.id}"
    try:
        known = run_ids(target, title)
        gh(["workflow", "run", os.path.basename(github_workflow.PATH), "--repo", target.name, "--ref", target.branch, "-f", f"commit={target.commit}",
            "-f", f"scope={scope}", "-f", f"machine={machine.id}", "-f", f"run_id={run_id}", "-f", f"areas={','.join(areas or [])}",
            "-f", f"code_ref={target.code_ref}"])
        github_run = find_run(target, title, known, time.monotonic() + FIND_SECONDS)
        conclusion = wait_for_run(target, github_run, machine.id, should_stop, on_progress)
        report = download_report(target, github_run, machine.id)
    except GithubError as error:
        return machines.unavailable(machine.id, str(error), time.monotonic() - started, GITHUB_EXPECTED)
    results = machines.mark_results(report, machine.id)
    if not results:
        return machines.unavailable(machine.id, f"uruchomienie {github_run} zakończone wynikiem {conclusion or 'nieznanym'} bez kroków w raporcie",
                                    time.monotonic() - started, GITHUB_EXPECTED)
    return results


def run_all(root: str, scope: str, areas: list[str] | None, config: dict, recorder: Recorder | None = None, run_id: str = "") -> list[AreaResult]:
    """Funkcja wykonuje przebieg wariantu github na wszystkich maszynach planu naraz i zwraca wyniki w kolejności planu.

    Zakres spoza full i release albo nieznana platforma to ValueError; niespełniony warunek wariantu daje krok missing każdej maszyny planu."""
    machines.check_scope(scope, "github")
    planned = machines.plan(config, github_workflow.RUNNERS)
    run_id = run_id or (recorder.log.id if recorder is not None else str(os.getpid()))
    try:
        target = Target(root)
        problem = target.problem() or ("" if target.resolve_code_ref() else "brak tagu wydania danaco-code-mcp")
    except GithubError as error:
        problem = str(error)
    if problem:
        return machines.run_units(planned, lambda machine: machines.unavailable(machine.id, problem, 0.0, GITHUB_EXPECTED), recorder)
    balance = minutes_line(target.name.split("/")[0])
    if balance:
        print(f"danaco-git-test: {balance}", file=sys.stderr)

    def should_stop() -> bool:
        """Zwraca prawdę, gdy dziennik przebiegu ma prośbę o zatrzymanie."""
        return recorder is not None and recorder.stop_requested()

    def on_progress(machine: str, data: dict) -> None:
        """Zapisuje stan uruchomienia maszyny w dzienniku przebiegu (zdarzenie `machine-progress`)."""
        if recorder is not None:
            recorder.log.event("machine-progress", machine=machine, **data)
    return machines.run_units(planned, lambda machine: run_machine(machine, target, scope, areas, run_id, should_stop, on_progress), recorder)


def available(root: str) -> str:
    """Funkcja zwraca opis brakującego warunku wariantu github dla repozytorium `root` albo pusty tekst, gdy wariant jest dostępny."""
    try:
        return Target(root).problem()
    except GithubError as error:
        return str(error)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
