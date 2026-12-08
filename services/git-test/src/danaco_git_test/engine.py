# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/engine.py
# Responsibility:   Engine: collects files by scope, runs the selected areas and returns the report.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/report.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Silnik: ustala pliki zakresu (staged: indeks, changed: pliki zmienione względem gałęzi bazowej, full i release: wszystkie śledzone), wczytuje konfigurację
repozytorium, uruchamia wybrane obszary i składa raport. Obszary uruchamiające testy działają w katalogu przebiegu z regułą tests.leaves-no-files. W zakresie staged
reguły funkcji zgłaszają tylko funkcje ze zmienionymi wierszami (moduł changed_lines)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import traceback
from collections.abc import Callable
from typing import TYPE_CHECKING

from danaco_git_test import changed_lines, follow, registry, sandbox
from danaco_git_test.area import SCOPES, AreaContext
from danaco_git_test.finding import FAIL, AreaResult, Finding
from danaco_git_test.providers import ProgramMissing, ProviderChain
from danaco_git_test.report import Report
from danaco_git_test.settings import Settings, child_environment

if TYPE_CHECKING:
    from danaco_git_test.recorder import Recorder

CONFIG_FILE = ".github/git-test.json"
MODES = ("check", "fix")


class GitTestError(ValueError):
    """Wyjątek GitTestError oznacza niepoprawne wywołanie albo konfigurację (zły katalog, tryb, zakres, plik konfiguracji)."""


def _git(root: str, *arguments: str) -> str:
    """Uruchamia git w repozytorium `root` ze środowiskiem programów potomnych i zwraca standardowe wyjście."""
    environment = child_environment()
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=environment, errors="replace")
    return done.stdout


def repository_root(path: str) -> str:
    """Zwraca korzeń repozytorium git zawierającego ścieżkę; poza repozytorium to GitTestError."""
    start = os.path.realpath(path)
    if not os.path.isdir(start):
        raise GitTestError(f"ścieżka {path} nie jest katalogiem")
    top = _git(start, "rev-parse", "--show-toplevel").strip()
    if not top:
        raise GitTestError(f"katalog {path} nie leży w repozytorium git")
    return os.path.realpath(top)


def tracked_files(root: str) -> list[str]:
    """Zwraca pliki śledzone przez git i nowe nieignorowane (istniejące na dysku)."""
    names = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    return sorted({name for name in names if name and os.path.isfile(os.path.join(root, name))})


def _staged_names(root: str, *against: str) -> set[str]:
    """Zwraca nazwy plików dodanych, zmienionych, skopiowanych lub przemianowanych w indeksie względem HEAD albo względem podanej rewizji."""
    names = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", *against).split("\0")
    return {name for name in names if name}


def staged_files(root: str) -> list[str]:
    """Zwraca pliki dodane, zmienione lub skopiowane w indeksie (istniejące na dysku).

    Podczas scalania (istnieje MERGE_HEAD) zwraca tylko pliki, których treść w indeksie różni się od obu rodziców: rozstrzygnięcia
    konfliktów i pliki zmienione po obu stronach. Zmiany przeniesione bez zmian z jednej strony przeszły kontrolę na swojej gałęzi,
    więc zatwierdzenie scalenia ich nie sprawdza ponownie.
    """
    names = _staged_names(root)
    merge_head = _git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD").strip()
    if merge_head:
        names &= _staged_names(root, merge_head)
    return sorted(name for name in names if os.path.isfile(os.path.join(root, name)))


def changed_files(root: str, base: str) -> list[str]:
    """Zwraca pliki zmienione względem punktu rozgałęzienia z gałęzią bazową (dodane, zmienione, skopiowane i przemianowane) oraz nowe nieignorowane; nieznana gałąź bazowa to GitTestError."""
    merge_base = _git(root, "merge-base", base, "HEAD").strip()
    if not merge_base:
        raise GitTestError(f"gałąź bazowa {base!r} nie istnieje w repozytorium albo nie ma wspólnej historii z HEAD; ustaw ją opcją --base albo zmienną DANACO_CODE_MCP_GIT_TEST_BASE")
    names = _git(root, "diff", "--name-only", "--diff-filter=ACMR", "-z", merge_base).split("\0")
    names += _git(root, "ls-files", "-z", "--others", "--exclude-standard").split("\0")
    return sorted({name for name in names if name and os.path.isfile(os.path.join(root, name))})


def scope_files(root: str, scope: str, base: str, everything: list[str]) -> list[str]:
    """Zwraca pliki zakresu: indeks (staged), zmienione względem bazy (changed) albo wszystkie śledzone (full i release)."""
    if scope == "staged":
        return staged_files(root)
    if scope == "changed":
        return changed_files(root, base)
    return everything


def load_config(root: str) -> dict:
    """Czyta .github/git-test.json; brak pliku to pusta konfiguracja, plik niepoprawny to GitTestError."""
    path = os.path.join(root, CONFIG_FILE)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError) as error:
        raise GitTestError(f"konfiguracja {CONFIG_FILE}: {error}") from None
    if not isinstance(data, dict):
        raise GitTestError(f"konfiguracja {CONFIG_FILE} musi być obiektem JSON")
    return data


def run_area(area, context: AreaContext) -> list[AreaResult]:
    """Funkcja uruchamia obszar; nieoczekiwany wyjątek obszaru nie przerywa przebiegu, tylko daje krok `fail` z ustaleniem `engine.area-crashed` (typ wyjątku, komunikat i miejsce w kodzie programu)."""
    try:
        return area.run(context)
    except ProgramMissing:
        raise
    except Exception as error:  # noqa: BLE001
        trace = traceback.extract_tb(error.__traceback__)
        place = f"{trace[-1].filename}:{trace[-1].lineno}" if trace else "nieznane"
        message = f"obszar {area.id} zakończył się wyjątkiem {type(error).__name__}: {error}; miejsce w programie: {place}"
        finding = Finding("engine.area-crashed", ".", 1, 1, message, "zgłoś błąd programu weryfikacji z tym komunikatem i danymi wejściowymi; pozostałe obszary zostały wykonane", area.id)
        return [AreaResult(area.id, f"{area.title}: błąd programu", FAIL, 0.0, [finding.render()], [finding])]


def _narrower(root: str, scope: str) -> Callable[[list[AreaResult]], list[AreaResult]]:
    """Zwraca funkcję zawężającą wyniki obszaru: w zakresie staged do funkcji ze zmienionymi wierszami indeksu (moduł changed_lines), w pozostałych bez zmian."""
    if scope != "staged":
        return lambda results: results
    changed = changed_lines.staged(lambda *arguments: _git(root, *arguments))
    return lambda results: changed_lines.narrow(results, changed)


def _requeue(done: list, queue: list, results: list[AreaResult], changed: list[str], recorder: Recorder | None) -> None:
    """Funkcja przenosi do kolejki wykonane obszary, których wejście obejmuje zmienione pliki nowego commita, i usuwa ich dotychczasowe wyniki."""
    again = [area for area in done if follow.affected(area, changed)]
    identifiers = {area.id for area in again}
    results[:] = [result for result in results if result.area not in identifiers]
    done[:] = [area for area in done if area.id not in identifiers]
    queue.extend(area for area in again if area not in queue)
    if recorder is not None:
        recorder.requeue(sorted(identifiers), changed)


def _run_units(selected: list, make_context: Callable[[], AreaContext], narrow: Callable[[list[AreaResult]], list[AreaResult]], results: list[AreaResult],
               recorder: Recorder | None, advance: Callable[[], list[str] | None] | None = None) -> None:
    """Funkcja wykonuje obszary z kolejki i dopisuje ich wyniki do `results`.

    Zapis przebiegu dostaje początek i koniec każdej jednostki, a prośba o zatrzymanie kończy pętlę przed kolejną jednostką. Funkcja `advance`
    (podążanie za commitami) po każdej jednostce zwraca pliki zmienione przez nowy commit, a wykonane obszary z tymi plikami wracają do kolejki."""
    queue, done = list(selected), []
    while queue:
        if recorder is not None and recorder.stop_requested():
            return
        area = queue.pop(0)
        if recorder is not None:
            recorder.unit_start(area.id)
        unit_results = narrow(run_area(area, make_context()))
        if recorder is not None:
            unit_results = recorder.unit_end(area.id, unit_results)
        results.extend(unit_results)
        done.append(area)
        changed = advance() if advance is not None else None
        if changed:
            _requeue(done, queue, results, changed, recorder)


def run(path: str = ".", *, mode: str = "check", scope: str = "full", areas: list[str] | None = None, settings: Settings | None = None,
        providers: ProviderChain | None = None, files: list[str] | None = None, recorder: Recorder | None = None,
        advance: Callable[[], list[str] | None] | None = None) -> Report:
    """Wykonuje weryfikację: mode check nie zmienia plików, mode fix stosuje poprawki obszarów; scope staged, changed, full albo release; areas zawęża obszary.

    Parametr files (względne ścieżki) zastępuje wyznaczanie plików zakresu, gdy wywołujący sam ustalił zakres; recorder zapisuje przebieg do dziennika
    (plan, jednostki, ustalenia, zatrzymanie na prośbę), a advance podąża za commitami (moduł follow)."""
    if mode not in MODES:
        raise GitTestError(f"tryb {mode!r} nie istnieje; dozwolone {list(MODES)}")
    if scope not in SCOPES:
        raise GitTestError(f"zakres {scope!r} nie istnieje; dozwolone {list(SCOPES)}")
    settings = settings or Settings.from_environment()
    registry.discover(settings.plugins)
    selected = registry.select(areas, scope)
    root = repository_root(path)
    config = load_config(root)
    chain = providers or ProviderChain.from_settings(settings)
    narrow = _narrower(root, scope)
    workdir = tempfile.mkdtemp(prefix="git-test-work-", dir=settings.workdir or None)
    started = time.perf_counter()
    results: list[AreaResult] = []
    if recorder is not None:
        recorder.plan([area.id for area in selected])

    def make_context() -> AreaContext:
        """Zwraca kontekst obszaru z plikami odczytanymi w chwili startu jednostki (po nowym commicie lista plików jest aktualna)."""
        everything = tracked_files(root)
        scoped = files if files is not None else scope_files(root, scope, settings.base, everything)
        return AreaContext(root, scope, mode, scoped, config, settings, chain, workdir, everything, scoped if scope in ("staged", "changed") else None)

    try:
        with sandbox.guarded(root, [area.id for area in selected], settings.workdir, results, (workdir,)):
            _run_units(selected, make_context, narrow, results, recorder, advance)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return Report(root, scope, mode, results, time.perf_counter() - started)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
