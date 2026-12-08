#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_go.py
# Responsibility:   Deep detection of defects in Go: vet, staticcheck, nilaway, data races, failing and hollow tests, surviving mutants.
# Dependencies:     go, staticcheck, nilaway, go-mutesting (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w Go: go vet, staticcheck (reguły błędów, uproszczeń i nieużywanego kodu), nilaway (możliwe dereferencje nil ze ścieżką przepływu),
go test -race (wyścigi danych z miejscem odczytu i zapisu), niezaliczone testy i paniki z miejscem ze stosu, testy-wydmuszki i przeżyłe mutanty (go-mutesting)."""
from __future__ import annotations

import json
import os
import re

from danaco_git_test import cache, test_events
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "go"
VET_LINE = re.compile(r"^(?P<path>[^\s#][^:\n]*\.go):(?P<line>\d+):(?:(?P<column>\d+):)? (?P<message>.*)$", re.MULTILINE)
TEST_LOCATION = re.compile(r"^\s+(?P<path>[^\s:]+_test\.go):(?P<line>\d+): (?P<message>.*)$")
FRAME = re.compile(r"^\s+(?P<path>/\S+\.go):(?P<line>\d+)(?: \+0x[0-9a-f]+)?\s*$")
TEST_FUNCTION = re.compile(r"^func (?P<name>Test\w*)\(\w+ \*testing\.T\) \{", re.MULTILINE)
ASSERTION = re.compile(r"\bt\.(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow|Run|Skip|Skipf)\b|\b(?:assert|require)\.\w+\(|\bpanic\(|\bb\.Fatal")
MUTANT_FAIL = re.compile(r'^FAIL "(?P<path>[^"]+)"')
HUNK = re.compile(r"^@{2} -(?P<old>\d+)(?:,\d+)? \+\d+(?:,\d+)? @{2}")


def go_environment(workdir: str) -> dict[str, str]:
    """Funkcja zwraca zmienne środowiska z pamięciami podręcznymi Go w trwałej pamięci repozytorium (poza przebiegiem z nią: w katalogu przebiegu) i lokalnym łańcuchem narzędzi."""
    return {"GOCACHE": cache.path("gocache", os.path.join(workdir, "gocache")), "GOMODCACHE": cache.path("gomod", os.path.join(workdir, "gomod")), "GOTOOLCHAIN": "local", "GOFLAGS": "-mod=mod"}


def modules(root: str) -> list[str]:
    """Funkcja zwraca katalogi modułów Go (z plikiem go.mod śledzonym przez git), bez korpusu błędów."""
    import subprocess
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    return sorted({os.path.dirname(name) or "." for name in done.stdout.split("\0") if os.path.basename(name) == "go.mod" and "/corpus/" not in name})


def module_path(directory: str) -> str:
    """Funkcja odczytuje ścieżkę modułu z go.mod."""
    for line in read_text(os.path.join(directory, "go.mod")).splitlines():
        if line.startswith("module "):
            return line.split()[1]
    return ""


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną głęboką: go vet, staticcheck i nilaway w każdym module."""
    found: list[Finding] = []
    for directory in modules(root):
        cwd = os.path.join(root, directory)
        found += _vet(root, cwd, workdir) + _staticcheck(root, cwd, workdir) + _nilaway(root, cwd, workdir)
    return found


def _vet(root: str, cwd: str, workdir: str) -> list[Finding]:
    code, output, errors = run_tool([need("go"), "vet", "./..."], cwd, 600, go_environment(workdir))
    found = []
    for match in VET_LINE.finditer(errors + output):
        found.append(Finding("go-vet", relative(root, os.path.normpath(os.path.join(cwd, match.group("path")))), int(match.group("line")), int(match.group("column") or 0),
                             match.group("message"), "Popraw konstrukcję zgłoszoną przez go vet.", "static-deep", ECOSYSTEM))
    if code not in (0, 1, 2) and not found:
        raise ToolFailure(f"go vet zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return found


def _staticcheck(root: str, cwd: str, workdir: str) -> list[Finding]:
    code, output, errors = run_tool([need("staticcheck"), "-f", "json", "-checks", "SA*,S1*,U1000", "./..."], cwd, 600, go_environment(workdir))
    found = []
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        location = item["location"]
        found.append(Finding(f"staticcheck:{item['code']}", relative(root, location["file"]), location["line"], location["column"], item["message"],
                             f"Reguła {item['code']}: staticcheck -explain {item['code']}", "static-deep", ECOSYSTEM))
    if code not in (0, 1) and not found:
        raise ToolFailure(f"staticcheck zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return found


def _nilaway(root: str, cwd: str, workdir: str) -> list[Finding]:
    path = module_path(cwd)
    code, output, errors = run_tool([need("nilaway"), "-pretty-print=false", "-json", f"-include-pkgs={path}", "./..."], cwd, 900, go_environment(workdir))
    start = output.find("{")
    found, seen = [], set()
    if start >= 0:
        for package in json.JSONDecoder().raw_decode(output[start:])[0].values():
            for item in package.get("nilaway", []):
                where = item["posn"].rsplit(":", 2)
                key = (where[0], where[1], where[2])
                if key in seen:
                    continue
                seen.add(key)
                found.append(Finding("nilaway:nil-panic", relative(root, where[0]), int(where[1]), int(where[2]), item["message"].splitlines()[0],
                                     "Sprawdź wartość przed dereferencją (nil) albo gwarantuj ją w typie.", "static-deep", ECOSYSTEM, stack=tuple(row.strip(" \t-") for row in item["message"].splitlines()[1:] if row.strip())))
    elif code not in (0, 3):
        raise ToolFailure(f"nilaway zakończył się kodem {code}: {errors.strip()[-200:]}")
    return found


def _test_events(output: str) -> dict[str, list[str]]:
    """Funkcja grupuje wyjście `go test -json` według pakietu i testu (klucz pakiet|test) w kolejności zdarzeń."""
    grouped: dict[str, list[str]] = {}
    failed: set[str] = set()
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        key = f"{event.get('Package', '')}|{event.get('Test', '')}"
        if event.get("Action") == "output":
            grouped.setdefault(key, []).extend(event["Output"].splitlines())
        if event.get("Action") == "fail":
            failed.add(key)
    return {key: lines for key, lines in grouped.items() if key in failed or any("WARNING: DATA RACE" in row for row in lines)}


def _frames(root: str, lines: list[str]) -> list[tuple[str, int]]:
    """Funkcja zwraca ujęcia stosu leżące w repozytorium (pliki .go pod korzeniem, poza biblioteką standardową i modułami)."""
    real = os.path.realpath(root)
    found = []
    for row in lines:
        match = FRAME.match(row)
        if match and os.path.realpath(match.group("path")).startswith(real + os.sep) and "/pkg/mod/" not in match.group("path"):
            found.append((relative(root, match.group("path")), int(match.group("line"))))
    return found


def go_test(root: str, config: dict, workdir: str, race: bool) -> list[Finding]:
    """Funkcja uruchamia `go test` (z detektorem wyścigów, gdy race=True) w każdym module i zwraca wyścigi danych albo niezaliczone testy i paniki."""
    found: list[Finding] = []
    for directory in modules(root):
        cwd = os.path.join(root, directory)
        arguments = [need("go"), "test", "-count=1", "-json", *(["-race"] if race else []), "./..."]
        code, output, errors = run_tool(arguments, cwd, int(config.get("test_timeout", 1800)), go_environment(workdir), test_events.go_reader(f"go:{directory}"))
        if code not in (0, 1) and not output:
            raise ToolFailure(f"go test zakończył się kodem {code}: {errors.strip()[-200:]}")
        for key, lines in _test_events(output).items():
            test = key.split("|", 1)[1] or "(pakiet)"
            if any("WARNING: DATA RACE" in row for row in lines):
                if race:
                    found.append(_race_finding(root, directory, test, lines))
            elif not race:
                found.append(_failure_finding(root, directory, test, lines))
    return found


def _race_finding(root: str, directory: str, test: str, lines: list[str]) -> Finding:
    frames = _frames(root, lines)
    path, line = frames[0] if frames else (directory, 0)
    accesses = [row.strip() for row in lines if re.match(r"^(Read|Write|Previous (read|write)) at ", row)]
    return Finding("race.data-race", path, line, 0, f"wyścig danych w teście {test}: " + "; ".join(accesses[:2]),
                   "Zsynchronizuj dostęp (mutex, kanał, sync/atomic) do współdzielonej zmiennej.", "race", ECOSYSTEM, reproduction=f"go test -race -run '^{test}$' -count=1 ./...",
                   stack=tuple(f"{p}:{n}" for p, n in frames))


def _failure_finding(root: str, directory: str, test: str, lines: list[str]) -> Finding:
    frames = _frames(root, lines)
    panic = next((row for row in lines if row.startswith("panic:")), "")
    place = next((match for match in (TEST_LOCATION.match(row) for row in lines) if match), None)
    if panic and frames:
        path, line = frames[0]
        message, kind = f"test {test} zakończył się paniką: {panic[7:]}", "exception"
    elif place:
        path, line = relative(root, os.path.join(root, directory, place.group("path"))), int(place.group("line"))
        message, kind = f"test {test} nie przeszedł: {place.group('message')}", "assertion"
    else:
        path, line, message, kind = directory, 0, f"test {test} nie przeszedł", "assertion"
    return Finding(f"test.failed.{kind}", path, line, 0, message, "Test ma przejść; popraw kod albo oczekiwanie testu.", "tests", ECOSYSTEM,
                   reproduction=f"go test -run '^{test}$' -count=1 ./...", stack=tuple(f"{p}:{n}" for p, n in frames))


def _body(text: str, start: int) -> str:
    """Funkcja zwraca treść bloku od klamry otwierającej na pozycji start z dopasowaniem klamer (z pominięciem literałów)."""
    depth, index, quote = 0, start, ""
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\" and quote != "`":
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
                return text[start + 1:index]
        index += 1
    return text[start + 1:]


def hollow_tests(root: str, files: list[str] | None) -> list[Finding]:
    """Funkcja wykrywa testy-wydmuszki Go: funkcje Test bez żadnego wywołania zgłaszającego niepowodzenie."""
    import subprocess
    if files is None:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
        files = [name for name in done.stdout.split("\0") if name]
    found = []
    for path in [name for name in files if name.endswith("_test.go") and "/corpus/" not in name and os.path.exists(os.path.join(root, name))]:
        text = read_text(os.path.join(root, path))
        for match in TEST_FUNCTION.finditer(text):
            if not ASSERTION.search(_body(text, match.end() - 1)):
                line = text.count("\n", 0, match.start()) + 1
                found.append(Finding("hollow.no-assertion", path, line, 1, f"test {match.group('name')} nigdy nie zgłasza niepowodzenia (brak t.Error, t.Fatal i asercji), więc przejdzie dla każdego wyniku kodu",
                                     "Dodaj sprawdzenie wyniku i t.Fatalf przy niezgodności.", "hollow", ECOSYSTEM))
    return found


def surviving_mutants(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje testy mutacyjne go-mutesting i zwraca przeżyłe mutanty z miejscem zmiany w pliku źródłowym."""
    found: list[Finding] = []
    for directory in modules(root):
        cwd = os.path.join(root, directory)
        scoped = [name for name in (files or []) if name.endswith(".go") and not name.endswith("_test.go") and name.startswith("" if directory == "." else directory + "/")]
        if files is not None and not scoped:
            continue
        targets = [os.path.relpath(os.path.join(root, name), cwd) for name in scoped] or ["./..."]
        code, output, errors = run_tool([need("go-mutesting"), f"--exec-timeout={config.get('mutation_test_timeout', 30)}", *targets], cwd,
                                        int(config.get("mutation_timeout", 1800)), go_environment(workdir))
        found += _parse_mutesting(root, cwd, output)
    return found


def _parse_mutesting(root: str, cwd: str, output: str) -> list[Finding]:
    """Funkcja czyta wyjście go-mutesting: różnica mutanta poprzedza wiersz FAIL (mutant przeżył), a PASS oznacza mutanta zabitego."""
    found, diff = [], []
    for row in output.splitlines():
        if row.startswith("--- Original"):
            diff = []
        if row.startswith(("PASS ", "SKIP ")):
            diff = []
            continue
        match = MUTANT_FAIL.match(row)
        if not match:
            diff.append(row)
            continue
        name = os.path.basename(match.group("path"))
        name = re.sub(r"\.\d+$", "", name)
        old, removed, added, current = 0, "", "", 0
        for item in diff:
            hunk = HUNK.match(item)
            if hunk:
                current = int(hunk.group("old"))
            elif item.startswith("-") and not item.startswith("---") and not removed:
                old, removed = current, item[1:]
                current += 1
            elif item.startswith("+") and not item.startswith("+++") and removed and not added:
                added = item[1:]
            elif item.startswith(" "):
                current += 1
        path = _source_of(root, cwd, name, old, removed)
        column = next((index for index, (a, b) in enumerate(zip(removed, added)) if a != b), 0) + 1
        if path and old:
            found.append(Finding("mutation.survived", path, old, column, f"mutant przeżył: „{removed.strip()}” zastąpiono „{added.strip()}”, a żaden test tego nie wykrył",
                                 "Dopisz test, który zawodzi dla zmienionego zachowania (wartość graniczna, dokładna asercja).", "mutation", ECOSYSTEM))
        diff = []
    return found


def _source_of(root: str, cwd: str, name: str, line: int, text: str) -> str:
    """Funkcja ustala plik źródłowy mutanta po nazwie pliku i treści wiersza w module."""
    for directory, _, names in os.walk(cwd):
        if name in names:
            path = os.path.join(directory, name)
            rows = read_text(path).split("\n")
            if 0 < line <= len(rows) and rows[line - 1] == text:
                return relative(root, path)
    return ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
