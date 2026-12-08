# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/src/danaco_git/repository_scaffold.py
# Responsibility:   Szablon repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Szablon repozytorium: profile, wykaz plików, podstawianie wartości i zapis plików z ich trybami (narzędzie GitRepository)."""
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
        """Zwraca słownik miejsc @@KLUCZ@@ szablonu i ich wartości dla tego projektu."""
        return {
            "PROJECT": self.project, "TITLE": self.title, "DESCRIPTION": self.description, "TAGLINE": self.tagline,
            "PROFILE": self.profile, "ORGANIZATION": self.owner, "DEFAULT_BRANCH": DEFAULT_BRANCH, "VERSION": INITIAL_VERSION,
            "DATE": self.date, "YEAR": self.year, "REQUIRED_DIRECTORIES": " ".join(PROFILES[self.profile]),
            "CODE_OWNERS": " ".join(self.code_owners),
            "PROJECT_DIRECTORY": self.project_directory, "STANDARD_MODE": self.standard_mode,
            "HOST_INDEPENDENT": "true" if self.host_independent else "false",
        }


def title_from_name(name: str) -> str:
    """Zamienia nazwę projektu na tytuł, na przykład danaco-foo-bar na Danaco Foo Bar."""
    return " ".join(part.capitalize() for part in name.split("-"))


def build_values(name: str, profile: str, description: str, tagline: str, title: str, owner: str,
                 code_owners: tuple[str, ...], project_directory: str, standard_mode: str = "block",
                 host_independent: bool = False) -> Values:
    """Buduje wartości szablonu z parametrów wywołania: tytuł z nazwy, gdy go nie podano, hasło z opisu oraz datę i rok bieżący w UTC."""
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
        """Zwraca wartość klucza dopasowanego miejsca; klucz spoza słownika daje ScaffoldError."""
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


#: Krotka opisuje pełny układ katalogu projektu (standard projektu 2.2): katalogi leżą względem korzenia projektu, rodzic przed dzieckiem.
PROJECT_DIRECTORIES = ("repository", "repository/main", "repository/worktree", "releases", "environments", "environments/previews", "environments/staging", "environments/production", "build", "data",
                       "data/staging", "data/production", "data/previews", "logs", "logs/staging", "logs/production", "requests", "requests/inbox", "requests/outbox",
                       "requests/state", "danaco-official")
DEPLOYMENTS_HEADER = "czas_utc\takcja\telement\tetap\twydanie\tcommit\twynik\tkonto\tpoprzednie\n"
#: Słownik wymienia pliki układu projektu: ścieżkę względem korzenia projektu i początkową treść.
PROJECT_FILES = (("logs/deployments.tsv", DEPLOYMENTS_HEADER), (".deployments.lock", ""))
#: Drzewo projektu do README: (nazwa, opis, dzieci); katalogi kont wstawia się przed `.deployments.lock`.
TREE = (
    ("README.md", "ten opis", ()),
    ("repository/", "repozytorium projektu", (("main/", "jedyny klon repozytorium, gałąź main", ()),
                                           ("worktree/", "drzewa robocze gałęzi w toku: <gałąź>/ (puste, gdy nic nie trwa)", ()))),
    ("releases/", "niezmienne wydania: releases/<element>/<RRRRMMDD-GGMMSS>-<commit>/", ()),
    ("environments/", "wskaźniki do wydań", (("previews/", "podglądy PR: pr-<N>/<element>", ()), ("staging/", "<element>/current", ()),
                                                ("production/", "<element>/current i previous", ()))),
    ("build/", "trwałe drzewa budowy poza repozytorium: build/<element>/", ()),
    ("data/", "trwałe dane niezależne od wydań", (("staging/", "data/staging/<element>/", ()), ("production/", "data/production/<element>/", ()),
                                               ("previews/", "dane podglądów: pr-<N>/", ()))),
    ("logs/", "dzienniki", (("deployments.tsv", "historia operacji wydań", ()), ("staging/", "logi plikowe: <element>/", ()), ("production/", "logi plikowe: <element>/", ()))),
    ("requests/", "wnioski projektu", (("inbox/", "wnioski o konta, porty i strony", ()), ("outbox/", "odpowiedzi", ()), ("state/", "stan wniosków", ()))),
    ("danaco-official/", "katalog konta danaco-official w projekcie", ()),
)
LOCK_ENTRY = (".deployments.lock", "blokada wykluczająca równoległe operacje wydań", ())
#: Wiersze tabeli README dla pozycji poza trzema stałymi wierszami szablonu: (pozycja, rola, kto tworzy, trwały).
ROWS = (("releases/", "niezmienne wydania tylko do odczytu", "wydanie serwerowe", "tak"), ("environments/", "wskaźniki do wydań (previews, staging, production)", "wydanie serwerowe", "tak"),
        ("build/", "trwałe drzewa budowy poza repozytorium", "skrypty budowy", "tak"), ("data/", "trwałe dane i bazy (staging, production, previews)", "aplikacje", "tak"),
        ("logs/", "deployments.tsv i logi plikowe (staging, production)", "wydanie serwerowe", "tak"), ("requests/", "wnioski projektu (inbox, outbox, state)", "projekt", "tak"),
        ("danaco-official/", "katalog konta danaco-official", "GitRepository", "tak"), (".deployments.lock", "blokada operacji wydań", "GitRepository", "tak"))


def tree_lines(entries: tuple, prefix: str = "") -> list[str]:
    """Zwraca wiersze drzewa dla wpisów (nazwa, opis, dzieci) z gałęziami `├──` i `└──`."""
    lines: list[str] = []
    for index, (name, comment, children) in enumerate(entries):
        last = index == len(entries) - 1
        lines.append(f"{prefix}{'└──' if last else '├──'} {name}" + (f"  {comment}" if comment else ""))
        lines += tree_lines(children, prefix + ("    " if last else "│   "))
    return lines


def project_tree(account_directories: tuple[str, ...]) -> tuple[str, str]:
    """Buduje pełne drzewo katalogów projektu (standard 2.2) i wiersze tabeli README; katalogi kont spoza układu stałego idą przed `.deployments.lock`."""
    fixed = {name.rstrip("/") for name, _, _ in TREE}
    extra = tuple(name for name in account_directories if name not in fixed)
    entries = TREE + tuple((f"{name}/", "katalog podany przez zlecającego", ()) for name in extra) + (LOCK_ENTRY,)
    rows = "".join(f"| `{name}` | {role} | {who} | {durable} |\n" for name, role, who, durable in ROWS[:-1])
    rows += "".join(f"| `{name}/` | katalog podany przez zlecającego | zlecający | tak |\n" for name in extra)
    rows += "| `{}` | {} | {} | {} |\n".format(*ROWS[-1])
    return "\n".join(tree_lines(entries)), rows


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
