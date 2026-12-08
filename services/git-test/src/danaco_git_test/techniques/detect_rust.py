#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_rust.py
# Responsibility:   Deep detection of defects in Rust: clippy pedantic, unsafe, failing and hollow tests, surviving mutants.
# Dependencies:     cargo, cargo-clippy, cargo-mutants (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w Rust: clippy w trybie pedantic z lintami panik, indeksowania i niedokumentowanego `unsafe`, niezaliczone testy z miejscem paniki,
testy-wydmuszki i przeżyłe mutanty (cargo-mutants) z miejscem zmiany."""
from __future__ import annotations

import json
import os
import re
import subprocess

from danaco_git_test import cache, test_events
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "rust"
CLIPPY_GROUPS = ("correctness", "suspicious", "perf")
CLIPPY_ALLOWED: tuple[str, ...] = ()
CLIPPY_EXTRA = ("unwrap_used", "indexing_slicing", "undocumented_unsafe_blocks", "await_holding_lock", "let_underscore_must_use", "cast_possible_truncation", "cast_possible_wrap", "cast_sign_loss",
                "float_cmp", "mut_mut", "large_futures", "manual_assert")
PANIC = re.compile(r"thread '(?P<test>[^']*)'(?: \(\d+\))? panicked at (?P<path>[^\s:]+):(?P<line>\d+):(?P<column>\d+):\n(?P<message>[^\n]*)")
MISSED = re.compile(r"^(?P<path>[^:\n]+):(?P<line>\d+):(?P<column>\d+): (?P<text>.*)$", re.MULTILINE)
TEST_FUNCTION = re.compile(r"#\[(?:[\w:]*::)?test(?:\([^)]*\))?\]\s*(?:#\[[^\]]*\]\s*)*(?:async\s+)?fn\s+(?P<name>\w+)\s*\([^)]*\)\s*(?:->\s*[^{]+)?\{")
ASSERTION = re.compile(r"\bassert\w*!|\bpanic!|\bunreachable!|\.unwrap\(|\.expect\(|\bprop_assert\w*!|\?;|\bshould_panic")


def cargo_directories(root: str) -> list[str]:
    """Funkcja zwraca katalogi główne projektów Cargo (bez członków obszaru roboczego i bez korpusu błędów)."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    directories = sorted({os.path.dirname(name) or "." for name in done.stdout.split("\0") if os.path.basename(name) == "Cargo.toml" and "/corpus/" not in name})
    workspaces = [item for item in directories if "[workspace]" in read_text(os.path.join(root, item, "Cargo.toml"))]
    return [item for item in directories if not any(item != space and (space == "." or item.startswith(space + "/")) for space in workspaces)]


def cargo_environment(workdir: str) -> dict[str, str]:
    """Funkcja zwraca zmienne środowiska Cargo z katalogiem budowy w trwałej pamięci repozytorium (poza przebiegiem z nią: w katalogu przebiegu)."""
    return {"CARGO_TARGET_DIR": cache.path("cargo-target", os.path.join(workdir, "cargo-target")), "CARGO_TERM_COLOR": "never"}


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną głęboką: cargo clippy z grupami correctness, suspicious i perf oraz lintami panik, indeksowania, rzutowań i `unsafe` (bez lintów stylu)."""
    allowed = config.get("clippy_allow", CLIPPY_ALLOWED)
    extra = config.get("clippy_extra", CLIPPY_EXTRA)
    flags = [*[item for name in config.get("clippy_groups", CLIPPY_GROUPS) for item in ("-W", f"clippy::{name}")], *[item for name in extra for item in ("-W", f"clippy::{name}")], *[item for name in allowed for item in ("-A", f"clippy::{name}")]]
    found: list[Finding] = []
    for directory in cargo_directories(root):
        cwd = os.path.join(root, directory)
        code, output, errors = run_tool([need("cargo"), "clippy", "--all-targets", "--message-format=json", "--", *flags], cwd, int(config.get("clippy_timeout", 1800)), cargo_environment(workdir))
        seen: set[tuple[str, str, int, int]] = set()
        for line in output.splitlines():
            if not line.startswith("{"):
                continue
            message = json.loads(line).get("message")
            if not message or message.get("level") not in ("warning", "error") or not message.get("spans"):
                continue
            span = next((item for item in message["spans"] if item.get("is_primary")), message["spans"][0])
            if os.path.isabs(span["file_name"]):
                continue
            code_name = (message.get("code") or {}).get("code")
            if not code_name or message["message"].startswith("aborting due to"):
                continue
            path = relative(root, os.path.normpath(os.path.join(cwd, span["file_name"])))
            key = (code_name, path, span["line_start"], span["column_start"])
            if key in seen:
                continue
            seen.add(key)
            found.append(Finding(code_name.replace("clippy::", "clippy:"), path, span["line_start"], span["column_start"], message["message"],
                                 (message.get("children") or [{}])[-1].get("message", "") if message.get("children") else "", "static-deep", ECOSYSTEM))
        if code not in (0, 101) and not found:
            raise ToolFailure(f"cargo clippy zakończył się kodem {code}: {errors.strip()[-200:]}")
    return found


def failed_tests(root: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia testy każdego projektu Cargo i zwraca niezaliczone z miejscem paniki (plik, wiersz, kolumna) i komunikatem."""
    found: list[Finding] = []
    for directory in cargo_directories(root):
        cwd = os.path.join(root, directory)
        code, output, errors = run_tool([need("cargo"), "test", "--no-fail-fast", "--quiet"], cwd, int(config.get("test_timeout", 1800)), cargo_environment(workdir),
                                        test_events.cargo_reader(f"cargo:{directory}"))
        if code not in (0, 101):
            raise ToolFailure(f"cargo test zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
        for match in PANIC.finditer(errors + output):
            path = relative(root, os.path.normpath(os.path.join(cwd, match.group("path"))))
            message = match.group("message")
            kind = "assertion" if message.startswith("assertion") else "exception"
            found.append(Finding(f"test.failed.{kind}", path, int(match.group("line")), int(match.group("column")), f"test {match.group('test')} nie przeszedł: {message}",
                                 "Test ma przejść; popraw kod albo oczekiwanie testu.", "tests", ECOSYSTEM, reproduction=f"cargo test {match.group('test')}"))
    return found


def _body(text: str, start: int) -> str:
    """Funkcja zwraca treść bloku od klamry otwierającej na pozycji start z dopasowaniem klamer (z pominięciem literałów łańcuchowych)."""
    depth, index, quote = 0, start, False
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == '"':
                quote = False
        elif char == '"':
            quote = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index]
        index += 1
    return text[start + 1:]


def hollow_tests(root: str, files: list[str] | None) -> list[Finding]:
    """Funkcja wykrywa testy-wydmuszki Rust: funkcje `#[test]` bez asercji, paniki, `unwrap`, `expect` i `?`."""
    if files is None:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
        files = [name for name in done.stdout.split("\0") if name]
    found = []
    for path in [name for name in files if name.endswith(".rs") and "/corpus/" not in name and os.path.exists(os.path.join(root, name))]:
        text = read_text(os.path.join(root, path))
        for match in TEST_FUNCTION.finditer(text):
            preface = text[max(0, match.start() - 80):match.start()]
            if not ASSERTION.search(_body(text, match.end() - 1)) and "should_panic" not in preface + match.group(0):
                line = text.count("\n", 0, match.start()) + 1
                found.append(Finding("hollow.no-assertion", path, line, 1, f"test {match.group('name')} nie ma asercji, paniki ani sprawdzenia wyniku, więc przejdzie dla każdego wyniku kodu",
                                     "Dodaj assert_eq! na wyniku wywołania.", "hollow", ECOSYSTEM))
    return found


def surviving_mutants(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje testy mutacyjne cargo-mutants i zwraca przeżyłe mutanty (plik z listy missed.txt) z miejscem i opisem zmiany."""
    found: list[Finding] = []
    for index, directory in enumerate(cargo_directories(root)):
        cwd = os.path.join(root, directory)
        scoped = [os.path.relpath(os.path.join(root, name), cwd) for name in (files or []) if name.endswith(".rs") and name.startswith("" if directory == "." else directory + "/")]
        if files is not None and not scoped:
            continue
        output_dir = os.path.join(workdir, f"mutants-{index}")
        arguments = [need("cargo"), "mutants", "--no-times", "-j", str(config.get("mutation_jobs", 2)), "-o", output_dir, *[item for name in scoped for item in ("-f", name)]]
        code, output, errors = run_tool(arguments, cwd, int(config.get("mutation_timeout", 3600)), cargo_environment(workdir))
        if code in (1, 4):
            raise ToolFailure(f"cargo mutants zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
        missed = os.path.join(output_dir, "mutants.out", "missed.txt")
        if not os.path.exists(missed):
            continue
        for match in MISSED.finditer(read_text(missed)):
            path = relative(root, os.path.normpath(os.path.join(cwd, match.group("path"))))
            found.append(Finding("mutation.survived", path, int(match.group("line")), int(match.group("column")), f"mutant przeżył: {match.group('text')}, a żaden test tego nie wykrył",
                                 "Dopisz test, który zawodzi dla zmienionego zachowania (wartość graniczna, dokładna asercja).", "mutation", ECOSYSTEM, reproduction="cargo mutants -f " + match.group("path")))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
