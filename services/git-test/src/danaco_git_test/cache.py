# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/cache.py
# Responsibility:   Persistent build cache of a repository shared by its worktrees and runs: location, directories per tool and pruning by size.
# Dependencies:     danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Trwała pamięć podręczna kompilacji repozytorium, wspólna dla jego drzew roboczych, migawek i kolejnych przebiegów.

Położenie: zmienna `DANACO_CODE_MCP_GIT_TEST_CACHE_DIR` (podkatalog z kluczem repozytorium), a bez niej `<projekt>/build/git-test`, gdy katalog
główny repozytorium leży w projekcie z katalogiem `build/` (układ projektu Danaco), inaczej `$XDG_CACHE_HOME/danaco-git-test/<klucz>`.
Kluczem jest nazwa katalogu głównego repozytorium i skrót ścieżki wspólnego katalogu git, więc drzewa robocze jednego repozytorium dzielą pamięć.

W bloku `using` techniki dostają podkatalogi narzędzi funkcją `path` (Cargo, Go, mypy, ruff, sccache); poza blokiem `path` zwraca katalog
zastępczy przebiegu. Po bloku, w którym użyto pamięci, `prune` usuwa najdawniej używane jednostki pamięci, dopóki rozmiar przekracza limit:
zmienna `DANACO_CODE_MCP_GIT_TEST_CACHE_MAX_GB`, pole `cache_max_gb` pliku `.github/git-test.json`, wartość domyślna 40.

Jednostką jest cały podkatalog narzędzia, a w katalogach budowy Cargo (`CARGO_DIRECTORIES`) pojedyncza sesja kompilacji przyrostowej
(`<profil>/incremental/<crate>`) albo jednostka kompilacji (wpisy `.fingerprint`, `deps` i `build` o wspólnym skrócie metadanych). Usunięcie
jednostki Cargo wymusza przebudowę tylko tej jednostki, więc reszta budowy zostaje ciepła. Jednostki użyte w bieżącym przebiegu nie są usuwane."""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass

from danaco_git_test import settings

DEFAULT_MAX_GB = 40
GIGABYTE = 1024 ** 3
CARGO_DIRECTORIES = ("cargo-target", "cargo-tsan")
CARGO_UNIT_HASH = re.compile(r"-([0-9a-f]{16})(?:\.[^/]*)?$")
CARGO_UNIT_PARTS = (".fingerprint", "deps", "build")

_ACTIVE: contextvars.ContextVar[tuple[str, set[str]] | None] = contextvars.ContextVar("danaco_git_test_cache", default=None)


def _common_directory(root: str) -> str:
    """Zwraca bezwzględną ścieżkę wspólnego katalogu git repozytorium (dla drzewa roboczego: katalogu git repozytorium głównego)."""
    done = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, check=False,
                          env=settings.child_environment(), errors="replace")
    return os.path.realpath(done.stdout.strip() or os.path.join(root, ".git"))


def cache_root(root: str) -> str:
    """Funkcja zwraca katalog pamięci podręcznej repozytorium `root` według kolejności opisanej w dokumentacji modułu."""
    common = _common_directory(root)
    main = os.path.dirname(common) if os.path.basename(common) == ".git" else common
    key = f"{os.path.basename(main) or 'repository'}-{hashlib.sha256(common.encode('utf-8')).hexdigest()[:12]}"
    configured = (settings.read(settings.PREFIX + "CACHE_DIR") or "").strip()
    if configured:
        return os.path.join(configured, key)
    build = os.path.join(os.path.dirname(main), "build")
    if os.path.isdir(build) and os.access(build, os.W_OK):
        return os.path.join(build, "git-test")
    base = (settings.read("XDG_CACHE_HOME") or "").strip() or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "danaco-git-test", key)


def limit_bytes(configured_gb: object = None) -> int:
    """Funkcja zwraca limit pamięci w bajtach: zmienna `DANACO_CODE_MCP_GIT_TEST_CACHE_MAX_GB`, pole `cache_max_gb` projektu, wartość domyślna."""
    valid = isinstance(configured_gb, int) and not isinstance(configured_gb, bool) and 1 <= configured_gb <= 100000
    return settings.integer("CACHE_MAX_GB", configured_gb if valid else DEFAULT_MAX_GB, 1, 100000) * GIGABYTE


@contextlib.contextmanager
def using(root: str, configured_gb: object = None) -> Iterator[str]:
    """Menedżer kontekstu udostępnia pamięć podręczną repozytorium `root` technikom bieżącego kontekstu i zwraca jej katalog; po bloku przycina pamięć.

    Argument `configured_gb` to pole `cache_max_gb` konfiguracji projektu; jednostki użyte od początku bloku nie są usuwane.
    """
    base = cache_root(root)
    used: set[str] = set()
    started = time.time()
    token = _ACTIVE.set((base, used))
    try:
        yield base
    finally:
        _ACTIVE.reset(token)
        if used:
            prune(base, limit_bytes(configured_gb), keep_after=started)


def path(name: str, fallback: str) -> str:
    """Funkcja zwraca podkatalog `name` pamięci podręcznej (tworzy go i odnotowuje użycie) albo `fallback` poza blokiem `using`."""
    active = _ACTIVE.get()
    if active is None:
        return fallback
    base, used = active
    directory = os.path.join(base, name)
    os.makedirs(directory, exist_ok=True)
    os.utime(directory)
    used.add(name)
    return directory


def _size(directory: str) -> int:
    """Zwraca łączny rozmiar plików katalogu w bajtach (bez podążania za dowiązaniami)."""
    total = 0
    for current, _directories, files in os.walk(directory):
        for name in files:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(current, name)).st_size
    return total


def remove_tree(directory: str) -> None:
    """Usuwa katalog razem z plikami tylko do odczytu (pamięć modułów Go ma prawa 0444 i katalogi 0555)."""
    def allow(function, target, _error) -> None:  # noqa: ANN001
        """Nadaje prawo zapisu wpisowi i katalogowi nadrzędnemu, a potem ponawia nieudaną operację usuwania; drugi błąd jest pomijany."""
        parent = os.path.dirname(target)
        with contextlib.suppress(OSError):
            os.chmod(parent, os.stat(parent).st_mode | stat.S_IWUSR | stat.S_IXUSR)
            os.chmod(target, os.stat(target).st_mode | stat.S_IWUSR)
        with contextlib.suppress(OSError):
            function(target)
    if sys.version_info >= (3, 12):
        shutil.rmtree(directory, onexc=allow)
    else:
        shutil.rmtree(directory, onerror=allow)


@dataclass
class Unit:
    """Klasa opisuje jednostkę przycinania: nazwę w wyniku, chwilę ostatniego użycia, rozmiar w bajtach i usuwane ścieżki."""

    name: str
    moment: float
    size: int
    paths: list[str]


def _entry_size(path: str) -> int:
    """Zwraca rozmiar pliku albo łączny rozmiar katalogu w bajtach."""
    if os.path.isdir(path) and not os.path.islink(path):
        return _size(path)
    with contextlib.suppress(OSError):
        return os.lstat(path).st_size
    return 0


def _file_use(path: str) -> float:
    """Zwraca późniejszą z chwil odczytu i zmiany pliku (0, gdy pliku nie ma)."""
    with contextlib.suppress(OSError):
        info = os.lstat(path)
        return max(info.st_atime, info.st_mtime)
    return 0.0


def _last_use(path: str) -> float:
    """Zwraca chwilę ostatniego użycia wpisu: dla pliku jego chwilę odczytu albo zmiany, dla katalogu najpóźniejszą z plików w środku.

    Czas odczytu katalogu nie jest brany pod uwagę, bo zmienia go każde wyliczenie zawartości, także przez samo przycinanie.
    """
    if not os.path.isdir(path) or os.path.islink(path):
        return _file_use(path)
    moments = [_file_use(os.path.join(current, name)) for current, _directories, files in os.walk(path) for name in files]
    if moments:
        return max(moments)
    with contextlib.suppress(OSError):
        return os.lstat(path).st_mtime
    return 0.0


def _profile_directories(target: str) -> list[str]:
    """Zwraca katalogi profili budowy Cargo (`<profil>` i `<cel>/<profil>`), czyli katalogi z podkatalogiem `.fingerprint`."""
    found = []
    for name in sorted(os.listdir(target)):
        first = os.path.join(target, name)
        if not os.path.isdir(first):
            continue
        if os.path.isdir(os.path.join(first, ".fingerprint")):
            found.append(first)
            continue
        found.extend(os.path.join(first, child) for child in sorted(os.listdir(first)) if os.path.isdir(os.path.join(first, child, ".fingerprint")))
    return found


def _incremental_units(profile: str, prefix: str) -> list[Unit]:
    """Zwraca jednostki przycinania kompilacji przyrostowej profilu: po jednej na katalog `incremental/<crate>`."""
    incremental = os.path.join(profile, "incremental")
    if not os.path.isdir(incremental):
        return []
    return [Unit(f"{prefix}/incremental/{name}", _last_use(os.path.join(incremental, name)), _entry_size(os.path.join(incremental, name)),
                 [os.path.join(incremental, name)]) for name in sorted(os.listdir(incremental))]


def cargo_units(target: str, label: str) -> list[Unit]:
    """Funkcja zwraca jednostki przycinania katalogu budowy Cargo: sesje kompilacji przyrostowej i jednostki kompilacji o wspólnym skrócie metadanych."""
    units: list[Unit] = []
    for profile in _profile_directories(target):
        prefix = f"{label}/{os.path.relpath(profile, target)}"
        units.extend(_incremental_units(profile, prefix))
        groups: dict[str, list[str]] = {}
        for part in CARGO_UNIT_PARTS:
            directory = os.path.join(profile, part)
            names = os.listdir(directory) if os.path.isdir(directory) else []
            for name in names:
                match = CARGO_UNIT_HASH.search(name)
                if match:
                    groups.setdefault(match.group(1), []).append(os.path.join(directory, name))
        for unit_hash, paths in sorted(groups.items()):
            moment = max(_last_use(path) for path in paths)
            units.append(Unit(f"{prefix}/{unit_hash}", moment, sum(_entry_size(path) for path in paths), sorted(paths)))
    return units


def cache_units(base: str) -> list[Unit]:
    """Funkcja zwraca jednostki przycinania pamięci `base`: podkatalogi narzędzi w całości, a katalogi budowy Cargo w podziale na jednostki."""
    units: list[Unit] = []
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if not os.path.isdir(path):
            continue
        if name in CARGO_DIRECTORIES:
            units.extend(cargo_units(path, name))
        else:
            units.append(Unit(name, os.stat(path).st_mtime, _size(path), [path]))
    return units


def _remove(path: str) -> None:
    """Usuwa plik albo katalog jednostki przycinania; brak wpisu nie jest błędem."""
    if os.path.isdir(path) and not os.path.islink(path):
        remove_tree(path)
    else:
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)


def prune(base: str, limit: int, keep_after: float | None = None) -> list[str]:
    """Funkcja usuwa najdawniej używane jednostki pamięci `base`, dopóki łączny rozmiar przekracza `limit` bajtów; zwraca nazwy usuniętych jednostek.

    Jednostki użyte w chwili `keep_after` albo później zostają, więc budowa bieżącego przebiegu nie jest przycinana.
    """
    if not os.path.isdir(base):
        return []
    units = cache_units(base)
    total = sum(unit.size for unit in units)
    removed = []
    for unit in sorted(units, key=lambda item: (item.moment, item.name)):
        if total <= limit:
            break
        if keep_after is not None and unit.moment >= keep_after:
            continue
        for path in unit.paths:
            _remove(path)
        total -= unit.size
        removed.append(unit.name)
    return removed

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
