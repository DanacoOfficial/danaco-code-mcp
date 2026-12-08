# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/host_units.py
# Responsibility:   Read-only model of a systemd host: path resolution inside a host root, unit files with drop-ins, environment files read by path keys only.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Model hosta systemd tylko do odczytu: rozwiązywanie ścieżek w korzeniu hosta (z dowiązaniami symbolicznymi), pliki jednostek z plikami uzupełniającymi `.d/*.conf` oraz pliki środowiska
czytane wyłącznie po kluczach, których wartości są ścieżkami. Wartości pozostałych kluczy nie opuszczają funkcji czytającej, więc sekrety nie trafiają do ustaleń."""
from __future__ import annotations

import fnmatch
import os
import re
import shlex
import stat
from collections.abc import Iterable
from dataclasses import dataclass, field

UNIT_SUFFIXES = (".service", ".socket", ".mount", ".path", ".timer")
MAX_LINKS = 40
MAX_FILE_BYTES = 2 * 1024 * 1024
SECRET_KEY = re.compile(r"SECRET|PASSW|TOKEN|PRIVATE|CREDENTIAL|SALT|API_?KEY|AUTH", re.IGNORECASE)
PATH_SUFFIX = re.compile(r"(?:^|_)(?:FILE|FILES|PATH|PATHS|DIR|DIRS|DIRECTORY|ROOT|HOME|SOCKET|CONFIG|CONF|CERT|CA|LOG|DATA|WORKDIR|STORAGE)$", re.IGNORECASE)
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
PLAIN_PATH = re.compile(r"^/[\w.@+-]+(?:/[\w.@+-]*)*$")


class Unreadable(Exception):
    """Wyjątek Unreadable oznacza, że brak uprawnień do katalogu na ścieżce uniemożliwia ustalenie, czy obiekt istnieje."""


@dataclass(frozen=True)
class Directive:
    """Klasa Directive opisuje jedno przypisanie klucza w pliku jednostki: plik (ścieżka na dysku), numer pierwszego wiersza, klucz i wartość."""

    file: str
    line: int
    key: str
    value: str


@dataclass
class Unit:
    """Klasa Unit opisuje jednostkę: nazwę, plik główny i przypisania z pliku głównego oraz z plików uzupełniających w kolejności stosowania."""

    name: str
    path: str
    directives: list[Directive] = field(default_factory=list)

    def values(self, key: str) -> list[Directive]:
        """Zwraca przypisania klucza po ostatnim pustym przypisaniu, które zeruje listę (zasada systemd dla kluczy listowych)."""
        result: list[Directive] = []
        for item in self.directives:
            if item.key != key:
                continue
            result = [] if not item.value.strip() else [*result, item]
        return result


@dataclass(frozen=True)
class EnvironmentEntry:
    """Klasa EnvironmentEntry opisuje zachowany wpis pliku środowiska: klucz, wartość będącą ścieżką bezwzględną i numer wiersza."""

    key: str
    value: str
    line: int


class Host:
    """Klasa Host reprezentuje korzeń hosta: `/` albo katalog udający system plików (korpus, testy); wszystkie ścieżki bezwzględne jednostek są rozwiązywane względem korzenia."""

    def __init__(self, root: str = "/") -> None:
        self.root = os.path.realpath(root)

    def join(self, parts: Iterable[str]) -> str:
        """Zwraca ścieżkę na dysku dla składników ścieżki hosta."""
        return os.path.join(self.root, *parts)

    def resolve(self, path: str) -> str | None:
        """Zwraca ścieżkę na dysku istniejącego obiektu po rozwinięciu dowiązań symbolicznych w obrębie korzenia hosta albo None, gdy obiekt nie istnieje lub dowiązania tworzą pętlę; brak uprawnień do katalogu na ścieżce zgłasza Unreadable."""
        pending = [part for part in path.split("/") if part][::-1]
        current: list[str] = []
        links = 0
        while pending:
            part = pending.pop()
            if part == ".":
                continue
            if part == "..":
                if current:
                    current.pop()
                continue
            candidate = self.join([*current, part])
            try:
                status = os.lstat(candidate)
            except (FileNotFoundError, NotADirectoryError):
                return None
            except PermissionError:
                raise Unreadable(candidate) from None
            if stat.S_ISLNK(status.st_mode):
                links += 1
                if links > MAX_LINKS:
                    return None
                target = os.readlink(candidate)
                if target.startswith("/"):
                    current = []
                pending.extend([piece for piece in target.split("/") if piece][::-1])
                continue
            current.append(part)
        return self.join(current)

    def find(self, path: str) -> str | None:
        """Zwraca ścieżkę na dysku jak `resolve`, a dla ścieżki zasłoniętej brakiem uprawnień zwraca None (nie wiadomo, czy obiekt istnieje)."""
        try:
            return self.resolve(path)
        except Unreadable:
            return None

    def is_directory(self, path: str) -> bool:
        """Zwraca prawdę, gdy ścieżka hosta istnieje i jest katalogiem."""
        real = self.find(path)
        return real is not None and os.path.isdir(real)

    def systemd_booted(self) -> bool:
        """Zwraca prawdę, gdy host działa pod systemd (istnieje katalog /run/systemd/system korzenia hosta)."""
        return self.is_directory("/run/systemd/system")

    def host_path(self, real: str) -> str:
        """Zwraca ścieżkę bezwzględną hosta dla ścieżki na dysku (usuwa korzeń hosta)."""
        relative = os.path.relpath(real, self.root)
        return "/" + relative.replace(os.sep, "/") if relative != "." else "/"

    def units(self, directories: Iterable[str], patterns: Iterable[str]) -> list[Unit]:
        """Zwraca jednostki z katalogów w kolejności pierwszeństwa (pierwszy katalog wygrywa nazwę), z plikami uzupełniającymi i tylko o nazwach pasujących do wzorców."""
        patterns = list(patterns) or ["*"]
        found: dict[str, Unit] = {}
        for directory in directories:
            real = self.find(directory)
            if real is None or not os.path.isdir(real):
                continue
            try:
                names = sorted(os.listdir(real))
            except OSError:
                continue
            for name in names:
                path = os.path.join(real, name)
                if name in found or not name.endswith(UNIT_SUFFIXES) or not os.path.isfile(path):
                    continue
                if not any(fnmatch.fnmatch(name, pattern) for pattern in patterns):
                    continue
                found[name] = Unit(name, path, self.directives(path, os.path.join(real, name + ".d")))
        return list(found.values())

    def directives(self, path: str, dropins: str) -> list[Directive]:
        """Zwraca przypisania pliku głównego jednostki, a po nich przypisania plików uzupełniających `*.conf` w kolejności nazw."""
        result = parse_directives(path)
        if os.path.isdir(dropins):
            for name in sorted(os.listdir(dropins)):
                if name.endswith(".conf"):
                    result.extend(parse_directives(os.path.join(dropins, name)))
        return result

    def environment(self, path: str) -> list[EnvironmentEntry]:
        """Czyta plik środowiska i zwraca wyłącznie wpisy, których wartość jest ścieżką bezwzględną, a klucz nie wygląda na sekret (klucz z końcówką ścieżki, na przykład `TOKEN_FILE`, jest zachowany)."""
        kept: list[EnvironmentEntry] = []
        for number, line in enumerate(read_lines(path), 1):
            match = ASSIGNMENT.match(line)
            if line.lstrip().startswith("#") or match is None:
                continue
            key, value = match.group(1), unquote(match.group(2))
            if not PLAIN_PATH.match(value):
                continue
            if SECRET_KEY.search(key) and not PATH_SUFFIX.search(key):
                continue
            kept.append(EnvironmentEntry(key, value, number))
        return kept


def read_lines(path: str) -> list[str]:
    """Zwraca wiersze pliku tekstowego (UTF-8, znaki niepoprawne zastąpione); plik nieczytelny albo większy niż limit daje pustą listę."""
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return []
        with open(path, encoding="utf-8", errors="replace") as stream:
            return stream.read().splitlines()
    except OSError:
        return []


def unquote(value: str) -> str:
    """Zwraca wartość bez jednej pary otaczających cudzysłowów."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_directives(path: str) -> list[Directive]:
    """Zwraca przypisania klucza z pliku jednostki: pomija komentarze i nagłówki sekcji, łączy wiersze zakończone ukośnikiem i zapisuje numer pierwszego wiersza przypisania."""
    result: list[Directive] = []
    lines = read_lines(path)
    index = 0
    while index < len(lines):
        start = index + 1
        text = lines[index].strip()
        index += 1
        while text.endswith("\\") and index < len(lines):
            text = text[:-1].rstrip() + " " + lines[index].strip()
            index += 1
        if not text or text[0] in "#;[" or "=" not in text:
            continue
        key, value = text.split("=", 1)
        result.append(Directive(path, start, key.strip(), value.strip()))
    return result


def inline_environment(directives: Iterable[Directive]) -> dict[str, str]:
    """Zwraca zmienne z kluczy `Environment=` zachowując wyłącznie wartości będące ścieżkami bezwzględnymi i klucze niebędące sekretami."""
    variables: dict[str, str] = {}
    for item in directives:
        if item.key != "Environment":
            continue
        try:
            pairs = shlex.split(item.value)
        except ValueError:
            continue
        for pair in pairs:
            key, _, value = pair.partition("=")
            if PLAIN_PATH.match(value) and not (SECRET_KEY.search(key) and not PATH_SUFFIX.search(key)):
                variables[key] = value
    return variables


VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def expand(text: str, variables: dict[str, str]) -> str | None:
    """Zwraca tekst z rozwiniętymi zmiennymi `$NAZWA` i `${NAZWA}` albo None, gdy zmienna jest nieznana lub tekst zawiera specyfikator `%`, którego nie da się rozwinąć bez systemd."""
    if "%" in text:
        return None
    missing = False

    def replace(match: re.Match[str]) -> str:
        nonlocal missing
        name = match.group(1) or match.group(2)
        if name not in variables:
            missing = True
            return ""
        return variables[name]

    result = VARIABLE.sub(replace, text)
    return None if missing else result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
