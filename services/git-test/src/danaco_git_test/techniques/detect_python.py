#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_python.py
# Responsibility:   Deep detection of defects in Python: strict types, bug patterns, failing and hollow tests, flaky tests, surviving mutants.
# Dependencies:     ruff, mypy, pytest, mutmut (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w Pythonie: analiza statyczna głęboka (ruff z regułami błędów, mypy w trybie ścisłym), niezaliczone testy z ustaleniem miejsca
z ujęcia stosu, testy-wydmuszki (bez asercji, tautologie, tylko migawki), testy niestabilne (powtórzenia) i przeżyłe mutanty (mutmut)."""
from __future__ import annotations

import ast
import glob
import dataclasses
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ElementTree

from danaco_git_test import cache, test_events

from danaco_git_test.techniques.compat import TOOLING_PREFIXES, Finding, ToolFailure, need, read_text, relative, run_tool
from danaco_git_test.techniques.mypy_groups import module_name, mypy_groups  # noqa: F401

ECOSYSTEM = "python"
#: Wywołania, które FastAPI i Starlette wymagają w wartościach domyślnych parametrów (wstrzykiwanie zależności); reguła B008 nie jest dla nich wadą.
RUFF_IMMUTABLE_CALLS = "lint.flake8-bugbear.extend-immutable-calls=[" + ", ".join(repr("fastapi." + name) for name in ("Depends", "Query", "Body", "File", "Form", "Header", "Cookie", "Path", "Security", "UploadFile")) + "]"
RUFF_SELECT = "B,F,E9,PLE,PLW,RET,SIM,ASYNC,RUF006,RUF012,S102,S110,S301,S307,S506,S602,S608"
TEST_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$|(^|/)tests?/[^/]*\.py$")
FRAME = re.compile(r"^(?P<path>[^\s:][^:\n]*\.py):(?P<line>\d+): ", re.MULTILINE)
SURVIVOR = re.compile(r"^\s*(?P<name>\S+): (?:survived|no tests|timeout|suspicious)\s*$", re.MULTILINE)
HUNK = re.compile(r"^@{2} -(?P<old>\d+)(?:,\d+)? \+(?P<new>\d+)(?:,\d+)? @{2}")
FAILED_LOCATION_LIMIT = 100


def is_test_path(path: str) -> bool:
    """Funkcja rozpoznaje plik testów po nazwie i katalogu."""
    return bool(TEST_FILE.search(path))


def virtual_environment(root: str, config: dict) -> tuple[str, list[str]]:
    """Funkcja zwraca interpreter i katalogi site-packages środowiska wirtualnego projektu (pole `python_venv`, domyślnie `.venv`) albo puste wartości, gdy go nie ma."""
    venv = os.path.join(root, config.get("python_venv", ".venv"))
    interpreter = os.path.join(venv, "bin", "python")
    if not os.path.exists(interpreter):
        return "", []
    return interpreter, sorted(glob.glob(os.path.join(venv, "lib", "python*", "site-packages")))


def python_path(root: str, config: dict) -> str:
    """Funkcja składa PYTHONPATH z katalogów konfiguracji (`pythonpath`) i site-packages środowiska wirtualnego projektu."""
    entries = [os.path.join(root, item) for item in config.get("pythonpath", [])] + virtual_environment(root, config)[1]
    return os.pathsep.join(entries)

ANNOTATION_CODES = ("no-untyped-def", "no-untyped-call", "type-arg", "no-any-return", "untyped-decorator", "var-annotated", "no-any-unimported")
ANNOTATION_ARGUMENTS = [item for code in ANNOTATION_CODES for item in ("--disable-error-code", code)]
TEST_IGNORED_CODES = ("attr-defined", "misc", "override", "union-attr")


def is_test_path(path: str) -> bool:
    """Funkcja rozpoznaje plik testowy po ścieżce (katalog tests lub nazwa test_*.py, *_test.py)."""
    name = os.path.basename(path)
    return "tests/" in path or name.startswith("test_") or name.endswith("_test.py")


def python_files(root: str, files: list[str] | None) -> list[str]:
    """Funkcja zwraca pliki Pythona do kontroli: wskazane albo wszystkie śledzone przez git (bez korpusu błędów weryfikacji)."""
    if files is None:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
        files = [name for name in done.stdout.split("\0") if name]
    return [name for name in files if name.endswith(".py") and "/corpus/" not in name and not name.startswith(TOOLING_PREFIXES) and os.path.exists(os.path.join(root, name))]


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną głęboką: ruff z regułami wzorców błędów i mypy w trybie ścisłym (null, typy, nieosiągalny kod, ignorowane wyniki)."""
    targets = python_files(root, files)
    if not targets:
        return []
    found = _ruff(root, targets, workdir, bool(config.get("fix"))) + _mypy(root, targets, config, workdir)
    seen: set[tuple[str, str, int, int]] = set()
    unique = []
    for item in found:
        key = (item.rule, item.path, item.line, item.column)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _ruff(root: str, targets: list[str], workdir: str, fix: bool = False) -> list[Finding]:
    """Funkcja zwraca ustalenia ruff; z fix=True stosuje poprawki bezpieczne i zwraca poprawione ustalenia z fix_applied=True obok pozostałych."""
    before = _ruff_run(root, targets)
    if not fix:
        return before
    program = need("ruff")
    code, _, errors = run_tool([program, "check", "--isolated", "--no-cache", "--select", RUFF_SELECT, "--config", RUFF_IMMUTABLE_CALLS, "--fix", "--exit-zero", *targets], root, 300)
    if code != 0:
        raise ToolFailure(f"ruff --fix zakończył się kodem {code}: {errors.strip()[-200:]}")
    remaining = _ruff_run(root, targets)
    left: dict[tuple[str, str, str], int] = {}
    for item in remaining:
        key = (item.rule, item.path, item.message)
        left[key] = left.get(key, 0) + 1
    result = list(remaining)
    for item in before:
        key = (item.rule, item.path, item.message)
        if left.get(key, 0) > 0:
            left[key] -= 1
        else:
            result.append(dataclasses.replace(item, fix_applied=True))
    return result


def _ruff_run(root: str, targets: list[str]) -> list[Finding]:
    program = need("ruff")
    code, output, errors = run_tool([program, "check", "--isolated", "--no-cache", "--select", RUFF_SELECT, "--config", RUFF_IMMUTABLE_CALLS, "--output-format", "json", *targets], root, 300)
    if code not in (0, 1):
        raise ToolFailure(f"ruff zakończył się kodem {code}: {errors.strip()[-200:]}")
    found = []
    for item in json.loads(output or "[]"):
        fix = item.get("fix") or {}
        found.append(Finding(f"ruff:{item['code']}", relative(root, item["filename"]), item["location"]["row"], item["location"]["column"], item["message"],
                             (fix.get("message") or "") + (" (poprawka bezpieczna)" if fix.get("applicability") == "safe" else ""), "static-deep", ECOSYSTEM))
    return found


def _mypy(root: str, targets: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia mypy osobno dla każdej grupy plików bez powtórzonej nazwy modułu i zwraca błędy typów."""
    found: list[Finding] = []
    for index, group in enumerate(mypy_groups(targets)):
        found += _mypy_group(root, group, config, workdir, index)
    return found


def _mypy_group(root: str, targets: list[str], config: dict, workdir: str, index: int = 0) -> list[Finding]:
    """Funkcja uruchamia mypy dla jednej grupy plików i zwraca błędy typów; inny kod wyjścia bez wyniku to ToolFailure."""
    program = need("mypy")
    environment = {"MYPY_CACHE_DIR": cache.path("mypy" if not index else f"mypy-{index}", os.path.join(workdir, f"mypy-cache-{index}"))}
    interpreter = virtual_environment(root, config)[0]
    arguments = [program, "--strict", "--ignore-missing-imports", "--explicit-package-bases", *ANNOTATION_ARGUMENTS, "--output", "json", *(["--python-executable", interpreter] if interpreter else []),
                 *config.get("mypy_arguments", []), *targets]
    code, output, errors = run_tool(arguments, root, 600, environment)
    found = []
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        if item.get("severity") != "error":
            continue
        if item.get("code") in TEST_IGNORED_CODES and is_test_path(relative(root, item["file"])):
            continue
        found.append(Finding(f"mypy:{item.get('code') or 'error'}", relative(root, item["file"]), item.get("line", 0), item.get("column", 0) + 1, item["message"],
                             item.get("hint") or "Typy muszą być zgodne w trybie ścisłym (null, adnotacje, zwracane wartości).", "static-deep", ECOSYSTEM))
    if code not in (0, 1) and not found:
        raise ToolFailure(f"mypy zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return found


def _locate_test(root: str, classname: str, name: str) -> tuple[str, int]:
    """Funkcja ustala plik i wiersz testu z nazwy klasy i nazwy przypadku junit (moduł.Klasa)."""
    parts = classname.split(".")
    for length in range(len(parts), 0, -1):
        candidate = os.path.join(*parts[:length]) + ".py"
        full = os.path.join(root, candidate)
        if not os.path.exists(full):
            continue
        try:
            tree = ast.parse(read_text(full))
        except (OSError, SyntaxError):
            return candidate, 0
        base = name.split("[")[0]
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == base:
                return candidate, node.lineno
        return candidate, 0
    return classname.replace(".", "/") + ".py", 0


def run_junit(root: str, config: dict, workdir: str, label: str, extra: list[str] | None = None) -> list[ElementTree.Element]:
    """Funkcja uruchamia pytest z raportem junit i zwraca przypadki testowe; brak testów to pusta lista."""
    program = need("pytest")
    report = os.path.join(workdir, f"junit-{label}.xml")
    environment = {"PYTHONDONTWRITEBYTECODE": "1"}
    if python_path(root, config):
        environment["PYTHONPATH"] = python_path(root, config)
    events = test_events.pytest_environment(environment)
    arguments = [program, "-q", "-p", "no:cacheprovider", *events, "--tb=short", f"--junitxml={report}", "-o", "junit_family=xunit2", f"--basetemp={os.path.join(workdir, 'pytest-basetemp-' + label)}", *config.get("pytest_arguments", []), *(extra or [])]
    code, output, errors = run_tool(arguments, root, int(config.get("test_timeout", 1800)), environment)
    if not os.path.exists(report):
        if code == 5:
            return []
        raise ToolFailure(f"pytest nie zapisał raportu (kod {code}): {(errors or output).strip()[-200:]}")
    return list(ElementTree.parse(report).getroot().iter("testcase"))


def failed_tests(root: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca niezaliczone testy z miejscem ustalonym z ostatniego ujęcia stosu leżącego w repozytorium oraz pełnym stosem."""
    found = []
    cases = run_junit(root, config, workdir, "tests")
    if not cases and any(is_test_path(name) for name in python_files(root, None)):
        found.append(Finding("environment.no-tests-run", ".", 0, 0, "pytest nie uruchomił żadnego testu mimo plików testów, więc testy Pythona są niesprawdzone",
                             "Sprawdź konfigurację pytest (testpaths, pythonpath) i zależności projektu (python_venv).", "tests", ECOSYSTEM))
    for case in cases:
        problem = case.find("failure") if case.find("failure") is not None else case.find("error")
        if problem is None:
            continue
        text = (problem.text or "")
        frames = [(relative(root, match.group("path")), int(match.group("line"))) for match in FRAME.finditer(text)]
        frames = [frame for frame in frames if not frame[0].startswith(("/", ".."))]
        test_path, test_line = _locate_test(root, case.get("classname", ""), case.get("name", ""))
        path, line = frames[-1] if frames else (test_path, test_line)
        detail = next((row[1:].strip() for row in text.splitlines() if row.startswith("E ")), problem.get("message", ""))
        kind = "assertion" if "assert" in (problem.get("message", "") + detail).lower() else "exception"
        found.append(Finding(f"test.failed.{kind}", path, line, 0, f"test {case.get('name')} nie przeszedł: {detail}",
                             "Test ma przejść; popraw kod albo oczekiwanie testu.", "tests", ECOSYSTEM,
                             reproduction=f"pytest {test_path}::{case.get('name', '').split('[')[0]}", stack=tuple(f"{p}:{n}" for p, n in frames)))
    return found


def tree_fingerprint(root: str) -> str:
    """Funkcja zwraca odcisk stanu plików śledzonych repozytorium: commit HEAD i zmiany plików śledzonych względem HEAD.

    Zmiana odcisku między powtórzeniami oznacza, że testy działały na różnej treści kodu. Pliki nieśledzone nie wchodzą do odcisku,
    bo zapisują je także testy zależne od stanu."""
    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, check=False, errors="replace").stdout
    return git("rev-parse", "HEAD") + git("diff", "HEAD", "--no-ext-diff", "--binary")


def flaky_tests(root: str, config: dict, workdir: str, repeats: int) -> list[Finding]:
    """Funkcja uruchamia testy kilka razy i zgłasza te, których wynik się zmienia między powtórzeniami (testy niestabilne)."""
    outcomes: dict[tuple[str, str], list[bool]] = {}
    fingerprints = [tree_fingerprint(root)]
    for index in range(max(2, repeats)):
        for case in run_junit(root, config, workdir, f"flaky-{index}"):
            failed = case.find("failure") is not None or case.find("error") is not None
            outcomes.setdefault((case.get("classname", ""), case.get("name", "")), []).append(not failed)
        fingerprints.append(tree_fingerprint(root))
    if len(set(fingerprints)) > 1:
        return [Finding("environment.tree-changed", ".", 0, 0, "pliki repozytorium zmieniły się między powtórzeniami testów, więc różne wyniki nie dowodzą niestabilności testów; "
                        "kontrola testów niestabilnych jest niesprawdzona",
                        "Nie zmieniaj plików w trakcie przebiegu albo uruchom przebieg z follow_commits=true (testy na migawce commita).", "flaky", ECOSYSTEM)]
    found = []
    for (classname, name), results in sorted(outcomes.items()):
        if len(set(results)) > 1:
            path, line = _locate_test(root, classname, name)
            found.append(Finding("flaky.test", path, line, 0, f"test {name} daje różne wyniki w kolejnych przebiegach ({sum(results)} zaliczonych z {len(results)})",
                                 "Test ma być deterministyczny: usuń zależność od kolejności, czasu, losowości i stanu poza katalogiem testu.", "flaky", ECOSYSTEM,
                                 reproduction=f"pytest {path}::{name.split('[')[0]} (powtórz {len(results)} razy)"))
    return found


ASSERTION_CALLS = ("assert", "raises", "warns", "fail", "approx", "expect", "check", "verify", "called", "mock_calls", "snapshot")


def _has_assertion(node: ast.AST) -> bool:
    """Funkcja sprawdza, czy ciało testu zawiera asercję: instrukcję assert, wywołanie assert*, pytest.raises, pytest.fail albo kontrolę mocka."""
    for child in ast.walk(node):
        if isinstance(child, ast.Assert):
            return True
        if isinstance(child, ast.Call):
            target = child.func.attr if isinstance(child.func, ast.Attribute) else getattr(child.func, "id", "")
            if target.lower().startswith(("assert", "raises", "warns", "fail", "expect", "check_", "verify")) or target in ("raises", "warns", "fail"):
                return True
    return False


def _tautology(node: ast.Assert) -> str:
    test = node.test
    if isinstance(test, ast.Constant) and test.value:
        return "asercja zawsze prawdziwa (stała)"
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is)) and ast.dump(test.left) == ast.dump(test.comparators[0]):
        return "asercja porównuje wyrażenie z samym sobą"
    return ""


def hollow_tests(root: str, files: list[str] | None) -> list[Finding]:
    """Funkcja wykrywa testy-wydmuszki w plikach testów: bez asercji, z asercją tautologiczną, z samym porównaniem migawki."""
    found = []
    for path in [name for name in python_files(root, files) if is_test_path(name)]:
        try:
            tree = ast.parse(read_text(os.path.join(root, path)))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test"):
                continue
            body = [item for item in node.body if not (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))]
            if not body or all(isinstance(item, (ast.Pass, ast.Expr)) and (isinstance(item, ast.Pass) or isinstance(item.value, ast.Constant)) for item in body):
                found.append(Finding("hollow.empty-body", path, node.lineno, node.col_offset + 1, f"test {node.name} ma puste ciało", "Test ma sprawdzać zachowanie kodu.", "hollow", ECOSYSTEM))
                continue
            if not _has_assertion(node):
                found.append(Finding("hollow.no-assertion", path, node.lineno, node.col_offset + 1, f"test {node.name} nie ma żadnej asercji, więc przejdzie dla każdego wyniku kodu",
                                     "Dodaj asercję na wyniku wywołania (wartość, wyjątek, zapis).", "hollow", ECOSYSTEM))
                continue
            for item in ast.walk(node):
                reason = _tautology(item) if isinstance(item, ast.Assert) else ""
                if reason:
                    found.append(Finding("hollow.tautology", path, item.lineno, item.col_offset + 1, f"test {node.name}: {reason}", "Porównaj wynik kodu z wartością oczekiwaną spoza testowanego wyrażenia.", "hollow", ECOSYSTEM))
    return found


def _copy_repository(root: str, destination: str) -> None:
    """Funkcja kopiuje pliki śledzone przez git do katalogu tymczasowego (mutacje nie dotykają repozytorium)."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    for name in [item for item in done.stdout.split("\0") if item]:
        source = os.path.join(root, name)
        if os.path.isfile(source) and not os.path.islink(source):
            target = os.path.join(destination, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)


def _mutmut_configuration(copy: str, source_paths: list[str]) -> None:
    """Funkcja dopisuje do pyproject.toml kopii sekcję [tool.mutmut] z katalogami kodu źródłowego, jeśli jej nie ma."""
    path = os.path.join(copy, "pyproject.toml")
    text = read_text(path) if os.path.exists(path) else ""
    if "[tool.mutmut]" in text:
        return
    section = "\n[tool.mutmut]\nsource_paths = " + json.dumps(source_paths) + "\n"
    if "[tool.pytest.ini_options]" not in text:
        section += "\n[tool.pytest.ini_options]\npythonpath = " + json.dumps(source_paths) + "\n"
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(section)


def _mutant_location(diff: str) -> tuple[str, int, int, str, str]:
    """Funkcja wyznacza z różnicy mutanta plik, wiersz i kolumnę zmiany oraz wiersze przed i po zmianie."""
    path, old_line, removed, added = "", 0, "", ""
    current = 0
    for row in diff.splitlines():
        if row.startswith("--- "):
            path = row[4:].strip()
        match = HUNK.match(row)
        if match:
            current = int(match.group("old"))
            continue
        if not current:
            continue
        if row.startswith("-") and not row.startswith("---") and not removed:
            old_line, removed = current, row[1:]
            current += 1
        elif row.startswith("+") and not row.startswith("+++") and removed and not added:
            added = row[1:]
        elif row.startswith(" "):
            current += 1
    column = next((index for index, (a, b) in enumerate(zip(removed, added)) if a != b), 0) + 1
    return path, old_line, column, removed.strip(), added.strip()


def surviving_mutants(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje testy mutacyjne mutmut na kopii repozytorium i zwraca przeżyłe mutanty (miejsce zmiany, oryginał i mutant) oraz wynik zbiorczy."""
    sources = [name for name in python_files(root, files) if not is_test_path(name)]
    if not sources:
        return []
    program = need("mutmut")
    copy = os.path.join(workdir, "mutmut-copy")
    shutil.rmtree(copy, ignore_errors=True)
    _copy_repository(root, copy)
    _mutmut_configuration(copy, sorted({os.path.dirname(name) or "." for name in sources}))
    timeout = int(config.get("mutation_timeout", 1800))
    environment = {"PYTHONDONTWRITEBYTECODE": "1"}
    entries = [os.path.join(copy, item) for item in config.get("pythonpath", [])] + virtual_environment(root, config)[1]
    if entries:
        environment["PYTHONPATH"] = os.pathsep.join(entries)
    code, output, errors = run_tool([program, "run", "--max-children", str(config.get("mutation_jobs", 4))], copy, timeout, environment)
    code, listing, _ = run_tool([program, "results"], copy, 120, environment)
    names = [match.group("name") for match in SURVIVOR.finditer(listing)]
    if code != 0 and not names and not os.path.isdir(os.path.join(copy, "mutants")):
        raise ToolFailure(f"mutmut nie wykonał pracy (kod {code}): {errors.strip()[-200:]}")
    wanted = {os.path.splitext(name)[0] for name in sources}
    found = []
    for name in names[:FAILED_LOCATION_LIMIT]:
        _, diff, _ = run_tool([program, "show", name], copy, 120, environment)
        path, line, column, before, after = _mutant_location(diff)
        if not path or os.path.splitext(path)[0] not in wanted:
            continue
        found.append(Finding("mutation.survived", path, line, column, f"mutant przeżył: „{before}” zastąpiono „{after}”, a żaden test tego nie wykrył",
                             "Dopisz test, który zawodzi dla zmienionego zachowania (wartość graniczna, dokładna asercja).", "mutation", ECOSYSTEM, reproduction=f"mutmut show {name}"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
