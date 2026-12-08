# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/follow.py
# Responsibility:   Commit snapshot of a run in a detached worktree and following new commits of the branch during the run.
# Dependencies:     danaco_git_test/settings.py, danaco_git_test/techniques/languages/ecosystems.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Migawka commita i podążanie za commitami.

Migawka to drzewo robocze `git worktree add --detach` w katalogu `tree` dziennika przebiegu: przebieg testuje zatwierdzony commit, więc edycja
plików w repozytorium w trakcie testów nie zmienia wyniku. Przy podążaniu za commitami po każdej jednostce migawka sprawdza HEAD repozytorium;
nowy commit przestawia drzewo migawki na ten commit i zwraca pliki zmienione między commitami. Jednostki już wykonane, których wejście obejmuje
zmieniony plik (obszar bez ekosystemów obejmuje każdy plik, obszar z ekosystemami pliki ich rozszerzeń i manifestów), wracają do kolejki."""
from __future__ import annotations

import os
import subprocess

from danaco_git_test import settings
from danaco_git_test.techniques.languages.ecosystems import ECOSYSTEMS


class SnapshotError(RuntimeError):
    """Wyjątek SnapshotError oznacza niepowodzenie polecenia git przy zakładaniu, przestawianiu albo usuwaniu migawki; komunikat podaje polecenie i błąd."""


def _git(root: str, *arguments: str) -> str:
    """Wykonuje git w katalogu `root` i zwraca standardowe wyjście; niepowodzenie to SnapshotError."""
    done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, env=settings.child_environment(), errors="replace")
    if done.returncode != 0:
        raise SnapshotError(f"git {' '.join(arguments)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout


class Snapshot:
    """Klasa Snapshot prowadzi drzewo robocze przebiegu na commicie HEAD repozytorium i przestawia je na nowe commity."""

    def __init__(self, root: str, directory: str) -> None:
        """Zakłada drzewo robocze `directory` na commicie HEAD repozytorium `root`."""
        self.root = root
        self.directory = directory
        self.commit = _git(root, "rev-parse", "HEAD").strip()
        _git(root, "worktree", "add", "--detach", "--quiet", directory, self.commit)

    def advance(self) -> list[str] | None:
        """Zwraca pliki zmienione od commita migawki, gdy HEAD repozytorium wskazuje nowy commit (migawka przechodzi na ten commit), a inaczej None."""
        head = _git(self.root, "rev-parse", "HEAD").strip()
        if head == self.commit:
            return None
        changed = [name for name in _git(self.root, "diff", "--name-only", self.commit, head).splitlines() if name]
        _git(self.directory, "checkout", "--detach", "--quiet", head)
        self.commit = head
        return changed

    def close(self) -> None:
        """Usuwa drzewo robocze migawki wraz z jego wpisem w repozytorium."""
        if os.path.isdir(self.directory):
            _git(self.root, "worktree", "remove", "--force", self.directory)


def affected(area: object, changed: list[str]) -> bool:
    """Funkcja zwraca prawdę, gdy zmienione pliki należą do wejścia obszaru.

    Obszar bez ekosystemów obejmuje każdy plik, a obszar z ekosystemami pliki o ich rozszerzeniach i ich manifesty."""
    ecosystems = getattr(area, "ecosystems", ())
    if not ecosystems:
        return bool(changed)
    extensions = tuple(extension for name in ecosystems for extension in ECOSYSTEMS.get(name, {}).get("extensions", ()))
    manifests = {manifest for name in ecosystems for manifest in ECOSYSTEMS.get(name, {}).get("manifests", ())}
    return any((extensions and name.endswith(extensions)) or os.path.basename(name) in manifests for name in changed)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
