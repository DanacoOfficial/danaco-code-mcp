# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_scaffold.py
# Responsibility:   Szablon repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Szablon repozytorium: profile, wykaz plików, podstawianie wartości i zapis plików z ich trybami (narzędzie GitRepositoryCreate)."""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass

TEMPLATES_DIRECTORY = os.path.join(os.path.dirname(os.path.realpath(__file__)), "templates")
DEFAULT_BRANCH = "main"
INITIAL_VERSION = "0.1.0"
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX_LENGTH = 60
DESCRIPTION_MIN_LENGTH = 20
DESCRIPTION_MAX_LENGTH = 340
TOPIC_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,49}$")
OWNER_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
CODE_OWNER_PATTERN = re.compile(r"^@[A-Za-z0-9][A-Za-z0-9-]*(?:/[A-Za-z0-9._-]+)?$")
PLACEHOLDER = re.compile(r"@@([A-Z_]+)@@")

#: Profile projektów określają katalogi wymagane w repozytorium.
PROFILES: dict[str, tuple[str, ...]] = {
    "aplikacja": ("apps", "deploy", "docs", "tests"),
    "usluga": ("services", "deploy", "docs", "tests"),
    "wieloskladnikowy": ("apps", "services", "packages", "contracts", "deploy", "docs", "tests"),
    "biblioteka": ("packages", "docs", "tests"),
    "konfiguracja": ("docs", "tests"),
    "archiwum": (),
}
#: Nazwy zadań workflow `ci.yml`; są wymaganymi kontrolami zestawu reguł gałęzi domyślnej.
REQUIRED_CHECKS = ("danaco/verification",)
PROFILE_TOPICS = {
    "aplikacja": "application", "usluga": "service", "wieloskladnikowy": "multi-component",
    "biblioteka": "library", "konfiguracja": "configuration", "archiwum": "archive",
}


class ScaffoldError(Exception):
    """Błąd szablonu albo parametrów szablonu; komunikat opisuje plik lub wartość."""


@dataclass(frozen=True)
class Entry:
    """Entry opisuje wiersz wykazu szablonu: plik docelowy, plik szablonu, warunek umieszczenia i tryb."""

    target: str
    template: str
    condition: str
    mode: int


@dataclass(frozen=True)
class Values:
    """Values przechowuje wartości podstawiane w szablonach."""

    project: str
    title: str
    description: str
    tagline: str
    profile: str
    owner: str
    code_owners: tuple[str, ...]
    project_directory: str
    date: str
    year: str
    standard_mode: str = "block"
    host_independent: bool = False

    def as_mapping(self) -> dict[str, str]:
        return {
            "PROJECT": self.project, "TITLE": self.title, "DESCRIPTION": self.description, "TAGLINE": self.tagline,
            "PROFILE": self.profile, "ORGANIZATION": self.owner, "DEFAULT_BRANCH": DEFAULT_BRANCH, "VERSION": INITIAL_VERSION,
            "DATE": self.date, "YEAR": self.year, "REQUIRED_DIRECTORIES": " ".join(PROFILES[self.profile]),
            "REQUIRED_CHECKS": ", ".join(REQUIRED_CHECKS), "CODE_OWNERS": " ".join(self.code_owners),
            "PROJECT_DIRECTORY": self.project_directory, "STANDARD_MODE": self.standard_mode,
            "HOST_INDEPENDENT": "true" if self.host_independent else "false",
        }


def title_from_name(name: str) -> str:
    """Zamienia nazwę projektu na tytuł, na przykład danaco-foo-bar na Danaco Foo Bar."""
    return " ".join(part.capitalize() for part in name.split("-"))


def build_values(name: str, profile: str, description: str, tagline: str, title: str, owner: str,
                 code_owners: tuple[str, ...], project_directory: str, standard_mode: str = "block",
                 host_independent: bool = False) -> Values:
    now = time.gmtime()
    return Values(project=name, title=title or title_from_name(name), description=description, tagline=tagline or description,
                  profile=profile, owner=owner, code_owners=code_owners, project_directory=project_directory,
                  standard_mode=standard_mode, host_independent=host_independent, date=time.strftime("%Y-%m-%d", now), year=str(now.tm_year))


def load_manifest(directory: str = TEMPLATES_DIRECTORY) -> list[Entry]:
    """Czyta manifest.tsv: kolumny target, template, condition i tryb ósemkowy; znak `#` otwiera komentarz."""
    entries: list[Entry] = []
    with open(os.path.join(directory, "manifest.tsv"), encoding="utf-8") as stream:
        for number, raw in enumerate(stream, start=1):
            line = raw.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            columns = line.split("\t")
            if len(columns) != 4:
                raise ScaffoldError(f"manifest.tsv, wiersz {number}: oczekiwano 4 kolumn, jest {len(columns)}")
            entries.append(Entry(columns[0], columns[1], columns[2], int(columns[3], 8)))
    return entries


def applies(entry: Entry, profile: str) -> bool:
    """Sprawdza, czy plik wchodzi do repozytorium o danym profilu: all, full (bez archiwum), archive, dir:<katalog>."""
    condition = entry.condition
    if condition == "all":
        return True
    if condition == "full":
        return profile != "archiwum"
    if condition == "archive":
        return profile == "archiwum"
    if condition.startswith("dir:"):
        return condition[4:] in PROFILES[profile]
    raise ScaffoldError(f"manifest.tsv: nieznany warunek {condition}")


def substitute(text: str, mapping: dict[str, str], source: str) -> str:
    """Podstawia @@KLUCZ@@; nieznany klucz jest błędem szablonu."""
    def replace(match: re.Match) -> str:
        key = match.group(1)
        if key not in mapping:
            raise ScaffoldError(f"szablon {source}: nieznane miejsce @@{key}@@")
        return mapping[key]
    return PLACEHOLDER.sub(replace, text)


def planned_files(profile: str, directory: str = TEMPLATES_DIRECTORY) -> list[str]:
    """Zwraca ścieżki plików repozytorium, które powstaną dla profilu."""
    return [entry.target for entry in load_manifest(directory) if applies(entry, profile)]


def render_repository(destination: str, values: Values, directory: str = TEMPLATES_DIRECTORY) -> list[str]:
    """Zapisuje pliki szablonu w katalogu repozytorium i zwraca ścieżki względne zapisanych plików."""
    mapping = values.as_mapping()
    written: list[str] = []
    for entry in load_manifest(directory):
        if not applies(entry, values.profile):
            continue
        with open(os.path.join(directory, "repository", entry.template), encoding="utf-8") as stream:
            content = substitute(stream.read(), mapping, entry.template)
        target = os.path.join(destination, entry.target)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.chmod(target, entry.mode)
        written.append(entry.target)
    return written


def project_tree(account_directories: tuple[str, ...]) -> tuple[str, str]:
    """Buduje drzewo katalogów projektu i wiersze tabeli dla katalogów kont do README katalogu projektu."""
    lines = ["├── README.md        ten opis", "├── repository/      klon repozytorium, gałąź main",
             "├── worktrees/       drzewa robocze gałęzi w toku (puste, gdy nic nie trwa)"]
    rows = ""
    for index, name in enumerate(account_directories):
        branch = "└──" if index == len(account_directories) - 1 else "├──"
        lines.append(f"{branch} {name}/ katalog podany przez zlecającego")
        rows += f"| `{name}/` | katalog podany przez zlecającego | zlecający | tak |\n"
    if not account_directories:
        lines[-1] = lines[-1].replace("├──", "└──", 1)
    return "\n".join(lines), rows


def render_project_readme(path: str, values: Values, account_directories: tuple[str, ...],
                          directory: str = TEMPLATES_DIRECTORY) -> None:
    """Zapisuje README.md katalogu projektu z templates/project/README.md."""
    tree, rows = project_tree(account_directories)
    mapping = {**values.as_mapping(), "PROJECT_TREE": tree, "ACCOUNT_ROWS": rows}
    with open(os.path.join(directory, "project", "README.md"), encoding="utf-8") as stream:
        content = substitute(stream.read(), mapping, "project/README.md")
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(content)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
