#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_js.py
# Responsibility:   Deep detection of defects in TypeScript and JavaScript: strict types, bug patterns, failing and hollow tests, surviving mutants.
# Dependencies:     tsc, oxlint, vitest (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py, services/git-test/src/danaco_git_test/techniques/jsmutate.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w TypeScript i JavaScript: tsc w trybie ścisłym z `noUncheckedIndexedAccess` (null, indeksy poza zakresem), oxlint z regułami
poprawności i podejrzanego kodu, niezaliczone testy vitest z miejscem z ujęcia stosu, testy-wydmuszki oraz przeżyłe mutanty (własny mutator)."""
from __future__ import annotations

import json
import os
import re
import subprocess

from danaco_git_test import test_events
from danaco_git_test.techniques import jsmutate
from danaco_git_test.techniques.compat import TOOLING_PREFIXES, Finding, ToolFailure, local_program, need, read_text, relative, run_tool

ECOSYSTEM = "typescript"
SOURCE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
TEST_FILE = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$|(^|/)(__tests__|tests?)/")
TSC_ERROR = re.compile(r"^(?P<path>.+?)\((?P<line>\d+),(?P<column>\d+)\): error (?P<code>TS\d+): (?P<message>.*)$")
ENVIRONMENT_CODES = {"TS2307", "TS2688", "TS7016", "TS2792", "TS2882", "TS5101", "TS5102", "TS5107", "TS5110"}
STACK_FRAME = re.compile(r"(?:\(|\s)(?P<path>/[^\s():]+|[A-Za-z]:[^\s():]+):(?P<line>\d+):(?P<column>\d+)")
#: Reguły kategorii podejrzanego kodu, które są preferencjami stylu, a nie wadami (obiekty z polami z podkreśleniem, kolejność tablic, zakres funkcji, this w eksporcie); dają szum bez wskazania błędu.
OXLINT_STYLE_RULES = ("no-underscore-dangle", "no-array-sort", "consistent-function-scoping", "no-this-in-exported-function")
TSC_FLAGS = ("--noEmit", "--strict", "--noUncheckedIndexedAccess", "--noImplicitReturns", "--noFallthroughCasesInSwitch")


def is_test_path(path: str) -> bool:
    """Funkcja rozpoznaje plik testów po nazwie i katalogu."""
    return bool(TEST_FILE.search(path))


def source_files(root: str, files: list[str] | None) -> list[str]:
    """Funkcja zwraca pliki TypeScript i JavaScript do kontroli: wskazane albo wszystkie śledzone (bez korpusu, bibliotek i plików wygenerowanych)."""
    if files is None:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
        files = [name for name in done.stdout.split("\0") if name]
    skipped = ("/corpus/", "node_modules/", "/dist/", "/build/", ".next/", ".min.")
    return [name for name in files if name.endswith(SOURCE_EXTENSIONS) and not name.startswith(TOOLING_PREFIXES) and not any(part in "/" + name for part in skipped) and os.path.exists(os.path.join(root, name))]


def project_directories(root: str) -> list[str]:
    """Funkcja zwraca katalogi (względem korzenia) z plikiem tsconfig.json śledzonym przez git, bez korpusu i bibliotek."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    names = [name for name in done.stdout.split("\0") if name.endswith("tsconfig.json") and "node_modules" not in name and "/corpus/" not in name]
    return sorted({os.path.dirname(name) or "." for name in names})


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną głęboką: tsc w trybie ścisłym dla każdego tsconfig.json oraz oxlint z regułami poprawności i podejrzanego kodu."""
    found: list[Finding] = []
    targets = source_files(root, files)
    if files is not None and not targets:
        return found
    for directory in project_directories(root):
        found += _tsc(root, directory, config)
    if targets:
        found += _oxlint(root, targets)
    return found


def _tsc(root: str, directory: str, config: dict) -> list[Finding]:
    program = need("tsc")
    cwd = os.path.join(root, directory)
    code, output, errors = run_tool([program, *TSC_FLAGS, "-p", ".", *config.get("tsc_arguments", [])], cwd, int(config.get("tsc_timeout", 900)))
    found, environment = [], 0
    for line in output.splitlines():
        match = TSC_ERROR.match(line)
        if not match:
            continue
        if match.group("code") in ENVIRONMENT_CODES:
            environment += 1
            continue
        path = relative(root, os.path.normpath(os.path.join(cwd, match.group("path"))))
        found.append(Finding(f"tsc:{match.group('code')}", path, int(match.group("line")), int(match.group("column")), match.group("message"),
                             "Typy ścisłe: obsłuż undefined i null, sprawdź indeks przed użyciem.", "static-deep", ECOSYSTEM))
    if code not in (0, 1, 2) and not found:
        raise ToolFailure(f"tsc zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    if environment:
        found.append(Finding("environment.missing-dependency", directory, 0, 0, f"tsc nie rozwiązał {environment} modułów albo typów (brak zainstalowanych zależności), więc kontrola typów jest niepełna",
                             "Zainstaluj zależności składnika (lockfile) i powtórz kontrolę.", "static-deep", ECOSYSTEM))
    return found


def _oxlint(root: str, targets: list[str]) -> list[Finding]:
    program = need("oxlint")
    code, output, errors = run_tool([program, "-f", "json", "-D", "correctness", "-D", "suspicious", *[item for rule in OXLINT_STYLE_RULES for item in ("-A", rule)], *targets], root, 300)
    start = output.find("{")
    if start < 0:
        if code not in (0, 1):
            raise ToolFailure(f"oxlint zakończył się kodem {code}: {errors.strip()[-200:]}")
        return []
    data = json.JSONDecoder().raw_decode(output[start:])[0]
    found = []
    for item in data.get("diagnostics", []):
        label = (item.get("labels") or [{}])[0].get("span", {})
        found.append(Finding(f"oxlint:{item.get('code') or 'diagnostic'}", relative(root, item.get("filename", "")), label.get("line", 0), label.get("column", 0), item.get("message") or "",
                             item.get("help") or "", "static-deep", ECOSYSTEM))
    return found


def _vitest_report(root: str, directory: str, config: dict, workdir: str) -> dict | None:
    """Funkcja uruchamia vitest z raportem JSON i reporterem zdarzeń testów; zwraca raport albo None, gdy składnik nie ma plików testów."""
    cwd = os.path.join(root, directory)
    program = local_program("vitest", cwd, root)
    report = os.path.join(workdir, f"vitest-{directory.replace('/', '_')}.json")
    arguments = [program, "run", "--reporter=json", *test_events.vitest_options(), f"--outputFile.json={report}", *config.get("vitest_arguments", [])]
    code, output, errors = run_tool(arguments, cwd, int(config.get("test_timeout", 1800)))
    if not os.path.exists(report):
        if "No test files found" in output + errors:
            return None
        raise ToolFailure(f"vitest nie zapisał raportu (kod {code}): {(errors or output).strip()[-200:]}")
    return json.loads(read_text(report))


def _case_finding(root: str, suite: dict, case: dict) -> Finding:
    """Funkcja zwraca ustalenie niezaliczonego testu vitest z miejscem z pierwszego ujęcia stosu leżącego w repozytorium."""
    message = (case.get("failureMessages") or [""])[0]
    frames = [(relative(root, match.group("path")), int(match.group("line")), int(match.group("column"))) for match in STACK_FRAME.finditer(message)]
    frames = [frame for frame in frames if "node_modules" not in frame[0] and not frame[0].startswith(("/", ".."))]
    path, line, column = frames[0] if frames else (relative(root, suite.get("name", "")), 0, 0)
    first = message.splitlines()[0] if message else "test zawiódł"
    return Finding("test.failed.assertion" if "AssertionError" in first or "expected" in first else "test.failed.exception", path, line, column,
                   f"test „{case.get('fullName')}” nie przeszedł: {first}", "Test ma przejść; popraw kod albo oczekiwanie testu.", "tests", ECOSYSTEM,
                   reproduction=f"vitest run {relative(root, suite.get('name', ''))} -t \"{case.get('title')}\"", stack=tuple(f"{p}:{n}:{c}" for p, n, c in frames))


def failed_tests(root: str, directory: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia vitest z raportem JSON i zwraca niezaliczone testy z miejscem z pierwszego ujęcia stosu leżącego w repozytorium."""
    data = _vitest_report(root, directory, config, workdir)
    if data is None:
        return []
    found = []
    if not data.get("numTotalTests"):
        found.append(Finding("environment.no-tests-run", directory, 0, 0, "vitest nie uruchomił żadnego testu mimo plików testów, więc testy są niesprawdzone",
                             "Sprawdź konfigurację vitest (include, root) i zależności składnika.", "tests", ECOSYSTEM))
    for suite in data.get("testResults", []):
        found.extend(_case_finding(root, suite, case) for case in suite.get("assertionResults", []) if case.get("status") == "failed")
    return found


TEST_CALL = re.compile(r"\b(?:it|test)(?:\.(?:each|only|concurrent))?\s*\(\s*(?P<quote>[\"'`])(?P<name>.*?)(?P=quote)\s*,\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_]\w*)\s*=>\s*\{")
ASSERTION = re.compile(r"\bexpect(?:Typeof)?\s*[(.]|\bassert[A-Za-z.]*\s*\(|\.should\b|\bt\.(?:is|true|false|deepEqual|throws|equal|truthy|falsy)\b|\bfail\s*\(|toThrow|rejects|resolves")
TAUTOLOGY = re.compile(r"expect\(\s*(?P<a>true|false|[\w.]+)\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\(\s*(?P=a)\s*\)")
SNAPSHOT_ONLY = re.compile(r"toMatch(?:Inline)?Snapshot\s*\(")


def _body(text: str, start: int) -> tuple[str, int]:
    """Funkcja zwraca treść bloku od klamry otwierającej na pozycji start (z dopasowaniem klamer, pomijając literały) i pozycję końca."""
    depth, index, quote = 0, start, ""
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'`":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index
        index += 1
    return text[start + 1:], len(text)


#: Publiczne nazwy funkcji pomocniczych dla modułów, które uruchamiają vitest i czytają bloki kodu (fuzzing właściwości).
vitest_report = _vitest_report
block_body = _body


def hollow_tests(root: str, files: list[str] | None) -> list[Finding]:
    """Funkcja wykrywa testy-wydmuszki vitest i jest: bez asercji, z asercją tautologiczną albo samymi migawkami."""
    found = []
    for path in [name for name in source_files(root, files) if is_test_path(name)]:
        text = read_text(os.path.join(root, path))
        for match in TEST_CALL.finditer(text):
            body, _ = _body(text, match.end() - 1)
            line = text.count("\n", 0, match.start()) + 1
            column = match.start() - (text.rfind("\n", 0, match.start()) + 1) + 1
            name = match.group("name")
            if not ASSERTION.search(body) and not SNAPSHOT_ONLY.search(body):
                found.append(Finding("hollow.no-assertion", path, line, column, f"test „{name}” nie ma żadnej asercji, więc przejdzie dla każdego wyniku kodu",
                                     "Dodaj asercję na wyniku wywołania (wartość, wyjątek, zapis).", "hollow", ECOSYSTEM))
            elif TAUTOLOGY.search(body):
                found.append(Finding("hollow.tautology", path, line, column, f"test „{name}” porównuje wartość z samą sobą",
                                     "Porównaj wynik kodu z wartością oczekiwaną spoza testowanego wyrażenia.", "hollow", ECOSYSTEM))
            elif SNAPSHOT_ONLY.search(body) and len(ASSERTION.findall(body)) == len(SNAPSHOT_ONLY.findall(body)):
                found.append(Finding("hollow.snapshot-only", path, line, column, f"test „{name}” sprawdza wyłącznie migawkę, która zatwierdza dowolny wynik",
                                     "Dodaj asercję na istotnych polach wyniku.", "hollow", ECOSYSTEM))
    return found


def surviving_mutants(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje testy mutacyjne własnym mutatorem na kopii repozytorium (vitest related) i zwraca przeżyłe mutanty."""
    sources = [name for name in source_files(root, files) if not is_test_path(name) and not name.endswith(".d.ts")]
    return jsmutate.run(root, sources, config, workdir) if sources else []

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
