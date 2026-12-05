# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_catalog.py
# Responsibility:   Opcjonalny wpis projektu w dokumencie katalogu projektów wskazanym przez zlecającego.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Opcjonalny wpis projektu w dokumencie katalogu projektów wskazanym przez zlecającego: gałąź i pull request bez scalania."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass

from danaco_git.repository_remote import GitHubClient, GitHubError

BULLET = re.compile(r"^- `([^`]+)/`")
SECTION_END = re.compile(r"^(?:---\s*|#{1,6} .*)$")
BRANCH_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,60}$")
CLONE_TIMEOUT_SECONDS = 300


class CatalogError(Exception):
    """CatalogError oznacza błąd wpisu w katalogu projektów: klonowanie, zmianę pliku, push albo utworzenie PR."""


@dataclass(frozen=True)
class CatalogTarget:
    """CatalogTarget opisuje dokument katalogu podany przez zlecającego: repozytorium, plik, nagłówek sekcji i szablon wiersza."""

    repository: str
    file: str
    section_pattern: str
    entry_template: str
    branch_prefix: str = "feat/project-"
    base_branch: str = "main"


@dataclass(frozen=True)
class CatalogResult:
    """CatalogResult przechowuje adres PR, nazwę gałęzi i numer PR potrzebny do cofnięcia wpisu."""

    url: str
    branch: str
    number: str
    repository: str


def entry_line(target: CatalogTarget, name: str, description: str, repository: str) -> str:
    """Buduje wiersz katalogu z szablonu zlecającego; dostępne pola to {name}, {description} i {repository}."""
    try:
        return target.entry_template.format(name=name, description=description.rstrip("."), repository=repository)
    except (KeyError, IndexError, ValueError) as error:
        raise CatalogError(f"entry_template: niepoprawny szablon wiersza ({error})") from error


def insert_entry(text: str, section_pattern: str, name: str, line: str) -> str:
    """Wstawia wiersz w kolejności alfabetycznej wśród punktorów sekcji; wpis już istniejący jest błędem."""
    lines = text.split("\n")
    pattern = re.compile(section_pattern)
    start = next((index for index, item in enumerate(lines) if pattern.search(item)), None)
    if start is None:
        raise CatalogError(f"w pliku katalogu brak sekcji o nagłówku zgodnym z {section_pattern}")
    end = next((index for index in range(start + 1, len(lines)) if SECTION_END.match(lines[index])), len(lines))
    position, last_end = end, start + 1
    for index in range(start + 1, end):
        match = BULLET.match(lines[index])
        if not match:
            continue
        if match.group(1) == name:
            raise CatalogError(f"projekt {name} jest już w sekcji katalogu")
        if match.group(1) > name and position == end:
            position = index
        last_end = index + 1
        while last_end < end and lines[last_end].startswith("  "):
            last_end += 1
    lines.insert(last_end if position == end else position, line)
    return "\n".join(lines)


def create_entry(client: GitHubClient, target: CatalogTarget, name: str, description: str, repository: str,
                 generator: str) -> CatalogResult:
    """Klonuje repozytorium katalogu do katalogu tymczasowego, dodaje wiersz, wypycha gałąź i otwiera PR bez scalania."""
    branch = f"{target.branch_prefix}{name}"
    if not BRANCH_PATTERN.match(branch):
        raise CatalogError(f"nazwa gałęzi {branch!r} jest niepoprawna")
    work = tempfile.mkdtemp(prefix="git-repository-catalog-")
    try:
        clone = os.path.join(work, "catalog")
        _git(client, ["clone", "--quiet", "--depth", "1", "--branch", target.base_branch,
                      f"https://github.com/{target.repository}.git", clone], work)
        _git(client, ["checkout", "--quiet", "-b", branch], clone)
        path = os.path.join(clone, target.file)
        with open(path, encoding="utf-8") as stream:
            updated = insert_entry(stream.read(), target.section_pattern, name, entry_line(target, name, description, repository))
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(updated)
        subject = f"docs(projects): register {name} in the project catalog"
        _git(client, ["commit", "--quiet", "--signoff", "-am", subject, "-m", f"Created by {generator}."], clone)
        _git(client, ["push", "--quiet", "--set-upstream", "origin", branch], clone)
        body = f"Wpis projektu `{name}` w katalogu projektów.\n\nZgłoszenie utworzone narzędziem {generator}."
        done = client.run(["gh", "pr", "create", "--repo", target.repository, "--base", target.base_branch, "--head", branch,
                           "--title", subject, "--body", body], cwd=clone)
        if done.returncode != 0:
            raise CatalogError(f"gh pr create: {done.stderr.strip()}")
        url = done.stdout.strip().splitlines()[-1]
        return CatalogResult(url=url, branch=branch, number=url.rstrip("/").rsplit("/", 1)[-1], repository=target.repository)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def withdraw_entry(client: GitHubClient, result: CatalogResult) -> None:
    """Cofa wpis: zamyka PR i usuwa gałąź utworzoną przez bieżące wywołanie."""
    done = client.run(["gh", "pr", "close", result.number, "--repo", result.repository, "--delete-branch"])
    if done.returncode != 0:
        raise GitHubError(0, f"zamknięcie PR {result.number}: {done.stderr.strip()}")


def _git(client: GitHubClient, arguments: list[str], cwd: str) -> None:
    """Uruchamia git z uwierzytelnieniem https przez pomocnika poświadczeń gh; błąd zgłasza CatalogError."""
    full = ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", *arguments]
    done = client.run(full, cwd=cwd, timeout=CLONE_TIMEOUT_SECONDS)
    if done.returncode != 0:
        raise CatalogError(f"git {arguments[0]}: {(done.stderr or done.stdout).strip()}")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
