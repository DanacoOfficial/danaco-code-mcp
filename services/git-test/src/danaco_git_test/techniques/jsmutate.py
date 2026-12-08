#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/jsmutate.py
# Responsibility:   Mutation testing of TypeScript and JavaScript with vitest related, independent of the version of vitest in the project.
# Dependencies:     vitest (program of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własny mutator TypeScript i JavaScript: dla każdej mutowalnej linii pliku źródłowego wprowadza jedną zmianę (porównania, operatory logiczne i arytmetyczne,
stałe liczbowe, wartości logiczne), uruchamia `vitest related` i zgłasza mutanty, których testy nie wykryły. Zastępuje Stryker, który wymaga w projekcie
vitest 4.1 i nie działa z natywnym kompilatorem TypeScript."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

from danaco_git_test.techniques.compat import Finding, ToolFailure, local_program, need, read_text, run_tool

ECOSYSTEM = "typescript"
STRING_OR_COMMENT = re.compile(r"""//.*$|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`""")
SKIPPED_LINE = re.compile(r"^\s*(?://|\*|/\*|import\b|export\s+(?:type|interface)\b|export\s+\*|type\s|interface\s|@|declare\b)|console\.|\bas const\b")
OPERATORS = (
    (re.compile(r"(?<![=!<>])===(?!=)"), "!==", "==="),
    (re.compile(r"!==(?!=)"), "===", "!=="),
    (re.compile(r"(?<![=!<>])==(?!=)"), "!=", "=="),
    (re.compile(r"(?<![=!<>])!=(?!=)"), "==", "!="),
    (re.compile(r"(?<=\s)>=(?=\s)"), ">", ">="),
    (re.compile(r"(?<=\s)>(?=\s)"), ">=", ">"),
    (re.compile(r"(?<=\s)<=(?=\s)"), "<", "<="),
    (re.compile(r"(?<=\s)<(?=\s)"), "<=", "<"),
    (re.compile(r"&&"), "||", "&&"),
    (re.compile(r"\|\|"), "&&", "||"),
    (re.compile(r"(?<=\s)\+(?=\s)"), "-", "+"),
    (re.compile(r"(?<=\s)-(?=\s)"), "+", "-"),
    (re.compile(r"(?<=\s)\*(?=\s)"), "/", "*"),
    (re.compile(r"(?<=\s)/(?=\s)"), "*", "/"),
    (re.compile(r"(?<=\s)%(?=\s)"), "*", "%"),
    (re.compile(r"\btrue\b"), "false", "true"),
    (re.compile(r"\bfalse\b"), "true", "false"),
)
NUMBER = re.compile(r"(?<![\w.$])\d+(?![\w.])")
DEFAULT_LIMIT = 120
DEFAULT_TEST_TIMEOUT = 120


def mask(line: str) -> str:
    """Funkcja zastępuje literały łańcuchowe i komentarze spacjami tej samej długości, aby operatory szukać tylko w kodzie."""
    return STRING_OR_COMMENT.sub(lambda match: " " * len(match.group(0)), line)


def mutants_of_line(line: str) -> list[tuple[int, str, str, str]]:
    """Funkcja zwraca mutanty jednego wiersza jako krotki: pozycja zmiany, nowy tekst wiersza, oryginalny i nowy fragment."""
    if not line.strip() or SKIPPED_LINE.search(line):
        return []
    masked = mask(line)
    found = []
    for pattern, replacement, original in OPERATORS:
        for match in pattern.finditer(masked):
            found.append((match.start(), line[:match.start()] + replacement + line[match.end():], original, replacement))
    for match in NUMBER.finditer(masked):
        new = str(int(match.group(0)) + 1)
        found.append((match.start(), line[:match.start()] + new + line[match.end():], match.group(0), new))
    return sorted(found)


def _copy(root: str, destination: str) -> None:
    """Funkcja kopiuje pliki śledzone do katalogu tymczasowego i dowiązuje katalogi node_modules oryginału."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    names = [name for name in done.stdout.split("\0") if name]
    for name in names:
        source = os.path.join(root, name)
        if os.path.isfile(source) and not os.path.islink(source):
            target = os.path.join(destination, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
    for name in names:
        if os.path.basename(name) == "package.json":
            directory = os.path.dirname(name)
            modules = os.path.join(root, directory, "node_modules")
            link = os.path.join(destination, directory, "node_modules")
            if os.path.isdir(modules) and not os.path.exists(link):
                os.symlink(modules, link)


def _project_directory(copy: str, path: str) -> str:
    """Funkcja zwraca katalog z package.json najbliższy plikowi (w górę drzewa, w granicach kopii)."""
    directory = os.path.dirname(os.path.join(copy, path))
    while directory.startswith(copy):
        if os.path.exists(os.path.join(directory, "package.json")):
            return directory
        directory = os.path.dirname(directory)
    return copy


def _run_related(program: str, directory: str, file: str, report: str, timeout: int) -> tuple[bool, int]:
    """Funkcja uruchamia testy powiązane z plikiem i zwraca informację, czy wszystkie przeszły, oraz liczbę uruchomionych testów."""
    if os.path.exists(report):
        os.remove(report)
    try:
        code, output, errors = run_tool([program, "related", "--run", "--reporter=json", f"--outputFile={report}", file], directory, timeout)
    except ToolFailure:
        return False, 1
    total = 0
    if os.path.exists(report):
        try:
            total = int(json.loads(read_text(report)).get("numTotalTests", 0))
        except (ValueError, OSError):
            total = 0
    return code == 0, total


def run(root: str, sources: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja mutuje pliki źródłowe w kopii repozytorium i zwraca przeżyłe mutanty oraz pliki bez testów powiązanych."""
    need("vitest")
    copy = os.path.join(workdir, "jsmutate-copy")
    shutil.rmtree(copy, ignore_errors=True)
    _copy(root, copy)
    limit = int(config.get("mutation_max", DEFAULT_LIMIT))
    timeout = int(config.get("mutation_test_timeout", DEFAULT_TEST_TIMEOUT))
    report = os.path.join(workdir, "jsmutate-report.json")
    found: list[Finding] = []
    remaining = limit
    for path in sources:
        full = os.path.join(copy, path)
        directory = _project_directory(copy, path)
        program = local_program("vitest", directory, copy)
        passed, total = _run_related(program, directory, os.path.relpath(full, directory), report, timeout)
        if total == 0:
            found.append(Finding("mutation.no-tests", path, 1, 1, "żaden test nie jest powiązany z plikiem, więc zmiana kodu nigdy nie zawiedzie testów",
                                 "Dodaj testy pliku (vitest related musi znaleźć co najmniej jeden test).", "mutation", ECOSYSTEM))
            continue
        if not passed:
            found.append(Finding("environment.mutation-baseline-failed", path, 0, 0, "testy powiązane z plikiem zawodzą bez mutacji, więc wynik mutacji byłby fałszywy",
                                 "Napraw niezaliczone testy i powtórz kontrolę.", "mutation", ECOSYSTEM))
            continue
        original = read_text(full).split("\n")
        for index, line in enumerate(original):
            for column, mutated, before, after in mutants_of_line(line):
                if remaining <= 0:
                    return found
                remaining -= 1
                changed = list(original)
                changed[index] = mutated
                with open(full, "w", encoding="utf-8", newline="") as stream:
                    stream.write("\n".join(changed))
                survived, _ = _run_related(program, directory, os.path.relpath(full, directory), report, timeout)
                if survived:
                    found.append(Finding("mutation.survived", path, index + 1, column + 1, f"mutant przeżył: „{before}” zastąpiono „{after}”, a żaden test tego nie wykrył",
                                         "Dopisz test, który zawodzi dla zmienionego zachowania (wartość graniczna, dokładna asercja).", "mutation", ECOSYSTEM,
                                         reproduction=f"zmień w {path}:{index + 1} „{before}” na „{after}” i uruchom vitest related {path}"))
        with open(full, "w", encoding="utf-8", newline="") as stream:
            stream.write("\n".join(original))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
