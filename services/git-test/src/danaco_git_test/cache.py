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
zastępczy przebiegu. Po bloku, w którym użyto pamięci, `prune` usuwa najdawniej używane podkatalogi ponad limit `CACHE_MAX_GB` (domyślnie 40)."""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator

from danaco_git_test import settings

DEFAULT_MAX_GB = 40
GIGABYTE = 1024 ** 3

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


@contextlib.contextmanager
def using(root: str) -> Iterator[str]:
    """Menedżer kontekstu udostępnia pamięć podręczną repozytorium `root` technikom bieżącego kontekstu i zwraca jej katalog; po bloku przycina pamięć."""
    base = cache_root(root)
    used: set[str] = set()
    token = _ACTIVE.set((base, used))
    try:
        yield base
    finally:
        _ACTIVE.reset(token)
        if used:
            prune(base, settings.integer("CACHE_MAX_GB", DEFAULT_MAX_GB, 1, 100000) * GIGABYTE)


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


def prune(base: str, limit: int) -> list[str]:
    """Funkcja usuwa najdawniej używane podkatalogi `base`, dopóki łączny rozmiar przekracza `limit` bajtów; zwraca nazwy usuniętych podkatalogów."""
    if not os.path.isdir(base):
        return []
    entries = sorted((os.stat(os.path.join(base, name)).st_mtime, name) for name in os.listdir(base) if os.path.isdir(os.path.join(base, name)))
    sizes = {name: _size(os.path.join(base, name)) for _moment, name in entries}
    total = sum(sizes.values())
    removed = []
    for _moment, name in entries:
        if total <= limit:
            break
        remove_tree(os.path.join(base, name))
        total -= sizes[name]
        removed.append(name)
    return removed

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
