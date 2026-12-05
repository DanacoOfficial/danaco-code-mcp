# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/engine.py
# Responsibility:   Engine: collects files by scope, runs the selected areas and returns the report.
# Dependencies:     danaco_verify/area.py, danaco_verify/registry.py, danaco_verify/report.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Silnik: ustala pliki zakresu (staged: indeks, full i release: wszystkie śledzone), wczytuje konfigurację repozytorium, uruchamia wybrane obszary i składa raport."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import traceback

from danaco_verify import registry
from danaco_verify.area import SCOPES, AreaContext
from danaco_verify.finding import FAIL, AreaResult, Finding
from danaco_verify.providers import ProgramMissing, ProviderChain
from danaco_verify.report import Report
from danaco_verify.settings import Settings

CONFIG_FILE = ".github/verify.json"
MODES = ("check", "fix")


class VerifyError(ValueError):
    """Wyjątek VerifyError oznacza niepoprawne wywołanie albo konfigurację (zły katalog, tryb, zakres, plik konfiguracji)."""


def _git(root: str, *arguments: str) -> str:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_") or key == "GIT_INDEX_FILE"}
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=environment, errors="replace")
    return done.stdout


def repository_root(path: str) -> str:
    """Zwraca korzeń repozytorium git zawierającego ścieżkę; poza repozytorium to VerifyError."""
    start = os.path.realpath(path)
    if not os.path.isdir(start):
        raise VerifyError(f"ścieżka {path} nie jest katalogiem")
    top = _git(start, "rev-parse", "--show-toplevel").strip()
    if not top:
        raise VerifyError(f"katalog {path} nie leży w repozytorium git")
    return os.path.realpath(top)


def tracked_files(root: str) -> list[str]:
    """Zwraca pliki śledzone przez git i nowe nieignorowane (istniejące na dysku)."""
    names = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    return sorted({name for name in names if name and os.path.isfile(os.path.join(root, name))})


def staged_files(root: str) -> list[str]:
    """Zwraca pliki dodane, zmienione lub skopiowane w indeksie (istniejące na dysku)."""
    names = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0")
    return [name for name in names if name and os.path.isfile(os.path.join(root, name))]


def load_config(root: str) -> dict:
    """Czyta .github/verify.json; brak pliku to pusta konfiguracja, plik niepoprawny to VerifyError."""
    path = os.path.join(root, CONFIG_FILE)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError) as error:
        raise VerifyError(f"konfiguracja {CONFIG_FILE}: {error}") from None
    if not isinstance(data, dict):
        raise VerifyError(f"konfiguracja {CONFIG_FILE} musi być obiektem JSON")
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


def run(path: str = ".", *, mode: str = "check", scope: str = "full", areas: list[str] | None = None, settings: Settings | None = None,
        providers: ProviderChain | None = None, files: list[str] | None = None) -> Report:
    """Wykonuje weryfikację: mode check nie zmienia plików, mode fix stosuje poprawki obszarów; scope staged, full albo release; areas zawęża obszary.

    Parametr files (względne ścieżki) zastępuje wyznaczanie plików zakresu, gdy wywołujący sam ustalił zakres."""
    if mode not in MODES:
        raise VerifyError(f"tryb {mode!r} nie istnieje; dozwolone {list(MODES)}")
    if scope not in SCOPES:
        raise VerifyError(f"zakres {scope!r} nie istnieje; dozwolone {list(SCOPES)}")
    settings = settings or Settings.from_environment()
    registry.discover(settings.plugins)
    selected = registry.select(areas, scope)
    root = repository_root(path)
    config = load_config(root)
    chain = providers or ProviderChain.from_settings(settings)
    everything = tracked_files(root)
    scoped = files if files is not None else (staged_files(root) if scope == "staged" else everything)
    workdir = tempfile.mkdtemp(prefix="verify-work-", dir=settings.workdir or None)
    started = time.perf_counter()
    results = []
    try:
        for area in selected:
            context = AreaContext(root, scope, mode, scoped, config, settings, chain, workdir, everything, scoped if scope == "staged" else None)
            results.extend(run_area(area, context))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return Report(root, scope, mode, results, time.perf_counter() - started)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
