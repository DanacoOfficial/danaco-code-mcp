# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/run_session.py
# Responsibility:   Opens and closes the run log of one command invocation: header, input digest, carried units on resume and the final status.
# Dependencies:     danaco_git_test/runs.py, danaco_git_test/recorder.py, danaco_git_test/report.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obsługa dziennika dla jednego wywołania polecenia: nowy przebieg albo wznowienie istniejącego.

Nagłówek stanu zapisuje korzeń repozytorium, commit HEAD, skrót wejścia (commit i wynik `git status --porcelain`), poziom, zakres i argumenty
wywołania. Wznowienie przenosi wyniki jednostek wykonanych w poprzednim przebiegu tylko wtedy, gdy skrót wejścia się nie zmienił; inaczej plan
obejmuje wszystkie jednostki od nowa i zdarzenie `inputs-changed` podaje powód."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from collections.abc import Callable

from danaco_git_test import runs, settings
from danaco_git_test.finding import AreaResult
from danaco_git_test.recorder import Recorder
from danaco_git_test.report import Report


def _git(root: str, *arguments: str) -> str:
    """Zwraca standardowe wyjście polecenia git w repozytorium `root` (pusty tekst przy błędzie)."""
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=settings.child_environment(), errors="replace")
    return done.stdout if done.returncode == 0 else ""


def inputs(root: str) -> tuple[str, str]:
    """Funkcja zwraca commit HEAD i skrót wejścia przebiegu: commit oraz stan drzewa roboczego i indeksu (`git status --porcelain` z treścią zmian)."""
    commit = _git(root, "rev-parse", "HEAD").strip()
    digest = hashlib.sha256()
    for part in (commit, _git(root, "status", "--porcelain=v1", "-z"), _git(root, "diff", "HEAD", "--no-color", "--no-ext-diff")):
        digest.update(part.encode("utf-8", "replace") + b"\0")
    return commit, digest.hexdigest()


def _progress_printer(enabled: bool | Callable[[str], None]) -> Callable[[str], None] | None:
    """Zwraca funkcję odbierającą wiersz postępu: podaną funkcję, wypisanie na stderr dla True albo None, gdy postęp jest wyłączony."""
    if callable(enabled):
        return enabled
    if not enabled:
        return None
    return lambda line: print(line, file=sys.stderr, flush=True)


def open_session(root: str, label: str, scope: str, argv: list[str], progress: bool | Callable[[str], None], resume: runs.RunLog | None = None,
                 prepared: str = "") -> Recorder:
    """Funkcja zakłada albo otwiera dziennik przebiegu, uruchamia zapis i zwraca go.

    Dziennik jest nowy, wznawiany (`resume`) albo przygotowany wcześniej o identyfikatorze `prepared`; przy wznowieniu z niezmienionym wejściem
    pole `carried` zapisu zawiera wyniki jednostek już wykonanych."""
    commit, digest = inputs(root)
    log = resume or (runs.RunLog.open(prepared) if prepared else runs.RunLog.create())
    previous = log.state() if resume is not None else {}
    header = {"root": root, "commit": commit, "inputs": digest, "label": label, "scope": scope, "argv": list(argv), "resumes": previous.get("resumes", 0)}
    recorder = Recorder(log, header, stall_seconds=settings.integer("STALL_SECONDS", 120, 5, 86400),
                        kill_seconds=settings.integer("STALL_KILL_SECONDS", 600, 10, 86400), progress=_progress_printer(progress))
    if resume is not None:
        log.clear_stop()
        recorder.state["resumes"] = previous.get("resumes", 0) + 1
        if previous.get("inputs") == digest:
            recorder.carried = {unit: [runs.result_from_dict(item) for item in previous.get("results", {}).get(unit, [])] for unit in previous.get("done_units", [])}
            log.event("resume", carried=sorted(recorder.carried))
        else:
            log.event("inputs-changed", previous_commit=previous.get("commit", ""), commit=commit,
                      reason="commit albo zmiany w drzewie roboczym różnią się od przerwanego przebiegu; wszystkie jednostki są wykonywane od nowa")
    return recorder.start()


def carried_results(recorder: Recorder) -> list[AreaResult]:
    """Funkcja zwraca wyniki jednostek przeniesionych z poprzedniego przebiegu w kolejności zapisu."""
    return [result for results in recorder.carried.values() for result in results]


def close_session(recorder: Recorder, report: Report, passed: bool, extra: dict) -> str:
    """Funkcja kończy zapis przebiegu i zwraca jego status.

    Status to `stopped`, gdy zostały jednostki niewykonane po prośbie o zatrzymanie, a inaczej `passed` albo `failed`."""
    pending = recorder.state["units"]["pending"]
    status = "stopped" if pending and recorder.stop_requested() else ("passed" if passed else "failed")
    recorder.finish(status, {**report.to_dict(), **extra})
    return status


def fail_session(recorder: Recorder, error: BaseException) -> None:
    """Funkcja kończy zapis przebiegu statusem `error` z opisem wyjątku (przerwanie z klawiatury, błąd konfiguracji, błąd programu)."""
    recorder.finish("error", {"error": f"{type(error).__name__}: {error}"})

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
