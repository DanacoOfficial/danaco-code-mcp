#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_rust.py
# Responsibility:   Deep detection of defects in Rust: clippy pedantic, unsafe, failing tests and doctests, hollow tests, surviving mutants.
# Dependencies:     cargo, cargo-clippy, cargo-nextest, cargo-mutants (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w Rust: clippy w trybie pedantic z lintami panik, indeksowania i niedokumentowanego `unsafe`, niezaliczone testy z miejscem paniki,
testy-wydmuszki i przeżyłe mutanty (cargo-mutants) z miejscem zmiany.

Katalog budowy: `build.target-dir` konfiguracji Cargo projektu (`.cargo/config.toml` katalogu projektu albo nadrzędnego, potem
`$CARGO_HOME/config.toml`), a bez niego katalog `cargo-target` trwałej pamięci repozytorium. Testy uruchamia cargo-nextest, gdy program jest
dostępny (pole `test_runner` obszaru: `auto`, `nextest`, `cargo`), a doctesty osobno `cargo test --doc`; bez nextest testy i doctesty uruchamia
`cargo test`."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib

from danaco_git_test import cache, settings, test_events
from danaco_git_test.providers import ProgramMissing
from danaco_git_test.techniques.compat import REMOTE_MARK, Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "rust"
CLIPPY_GROUPS = ("correctness", "suspicious", "perf")
CLIPPY_ALLOWED: tuple[str, ...] = ()
CLIPPY_EXTRA = ("unwrap_used", "indexing_slicing", "undocumented_unsafe_blocks", "await_holding_lock", "let_underscore_must_use", "cast_possible_truncation", "cast_possible_wrap", "cast_sign_loss",
                "float_cmp", "mut_mut", "large_futures", "manual_assert")
PANIC = re.compile(r"thread '(?P<test>[^']*)'(?: \(\d+\))? panicked at (?P<path>[^\s:]+):(?P<line>\d+):(?P<column>\d+):\n(?P<message>[^\n]*)")
MISSED = re.compile(r"^(?P<path>[^:\n]+):(?P<line>\d+):(?P<column>\d+): (?P<text>.*)$", re.MULTILINE)
TEST_FUNCTION = re.compile(r"#\[(?:[\w:]*::)?test(?:\([^)]*\))?\]\s*(?:#\[[^\]]*\]\s*)*(?:async\s+)?fn\s+(?P<name>\w+)\s*\([^)]*\)\s*(?:->\s*[^{]+)?\{")
ASSERTION = re.compile(r"\bassert\w*!|\bpanic!|\bunreachable!|\.unwrap\(|\.expect\(|\bprop_assert\w*!|\?;|\bshould_panic")
CARGO_CONFIG_NAMES = ("config", "config.toml")  # Cargo czyta plik bez rozszerzenia, gdy w katalogu są oba.
DOCTEST_SECTION = re.compile(r"^---- (?P<path>\S+) - (?P<item>.+?) \(line (?P<line>\d+)\) stdout ----$(?P<body>.*?)(?=^---- |^failures:$|\Z)", re.MULTILINE | re.DOTALL)
DOCTEST_PANIC = re.compile(r"panicked at [^\n]*:\n(?P<message>[^\n]*)")
TEST_RUNNERS = ("auto", "nextest", "cargo")
NEXTEST_TESTS_FAILED = 100
NO_LIBRARY = "no library targets found"


def cargo_directories(root: str) -> list[str]:
    """Funkcja zwraca katalogi główne projektów Cargo (bez członków obszaru roboczego i bez korpusu błędów)."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    directories = sorted({os.path.dirname(name) or "." for name in done.stdout.split("\0") if os.path.basename(name) == "Cargo.toml" and "/corpus/" not in name})
    workspaces = [item for item in directories if "[workspace]" in read_text(os.path.join(root, item, "Cargo.toml"))]
    return [item for item in directories if not any(item != space and (space == "." or item.startswith(space + "/")) for space in workspaces)]


def _configured_target_dir(config_path: str) -> str:
    """Zwraca wartość `build.target-dir` pliku konfiguracji Cargo albo pusty napis; brak pliku i plik niepoprawny dają pusty napis."""
    try:
        with open(config_path, "rb") as stream:
            data = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    build = data.get("build")
    value = build.get("target-dir") if isinstance(build, dict) else None
    return value.strip() if isinstance(value, str) else ""


def _config_file(directory: str) -> str:
    """Zwraca plik konfiguracji Cargo katalogu: `config`, gdy istnieje (Cargo wybiera go przed `config.toml`), inaczej `config.toml`."""
    for name in CARGO_CONFIG_NAMES:
        if os.path.isfile(os.path.join(directory, name)):
            return os.path.join(directory, name)
    return os.path.join(directory, CARGO_CONFIG_NAMES[-1])


def project_target_directory(cwd: str) -> str:
    """Funkcja zwraca katalog budowy ustawiony przez konfigurację Cargo projektu albo pusty napis, gdy żadna konfiguracja go nie ustawia.

    Kolejność jest taka jak w Cargo: `.cargo/config.toml` katalogu `cwd` i kolejnych katalogów nadrzędnych, potem `$CARGO_HOME/config.toml`.
    Ścieżka względna odnosi się do katalogu nadrzędnego względem katalogu z plikiem konfiguracji.
    """
    if not cwd:
        return ""
    current = os.path.abspath(cwd)
    while True:
        value = _configured_target_dir(_config_file(os.path.join(current, ".cargo")))
        if value:
            return os.path.normpath(os.path.join(current, value))
        if os.path.dirname(current) == current:
            break
        current = os.path.dirname(current)
    home = (settings.read("CARGO_HOME") or "").strip() or os.path.join(os.path.expanduser("~"), ".cargo")
    value = _configured_target_dir(_config_file(home))
    return os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(home)), value)) if value else ""


def cargo_environment(workdir: str, cwd: str = "") -> dict[str, str]:
    """Funkcja zwraca zmienne środowiska Cargo z katalogiem budowy projektu `cwd` (`build.target-dir`).

    Bez ustawienia projektu katalogiem budowy jest katalog w trwałej pamięci repozytorium, a w przebiegu bez niej katalog przebiegu.
    """
    target = project_target_directory(cwd) or cache.path("cargo-target", os.path.join(workdir, "cargo-target"))
    return {"CARGO_TARGET_DIR": target, "CARGO_TERM_COLOR": "never"}


def _clippy_finding(root: str, cwd: str, line: str, seen: set[tuple[str, str, int, int]]) -> Finding | None:
    """Zwraca ustalenie z wiersza JSON programu cargo clippy albo None dla wiersza bez nowego ostrzeżenia kodu projektu."""
    if not line.startswith("{"):
        return None
    message = json.loads(line).get("message")
    if not message or message.get("level") not in ("warning", "error") or not message.get("spans"):
        return None
    span = next((item for item in message["spans"] if item.get("is_primary")), message["spans"][0])
    code_name = (message.get("code") or {}).get("code")
    if os.path.isabs(span["file_name"]) or not code_name or message["message"].startswith("aborting due to"):
        return None
    path = relative(root, os.path.normpath(os.path.join(cwd, span["file_name"])))
    key = (code_name, path, span["line_start"], span["column_start"])
    if key in seen:
        return None
    seen.add(key)
    hint = (message.get("children") or [{}])[-1].get("message", "") if message.get("children") else ""
    return Finding(code_name.replace("clippy::", "clippy:"), path, span["line_start"], span["column_start"], message["message"], hint, "static-deep", ECOSYSTEM)


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną głęboką: cargo clippy z grupami correctness, suspicious i perf oraz lintami panik, indeksowania, rzutowań i `unsafe` (bez lintów stylu)."""
    allowed = config.get("clippy_allow", CLIPPY_ALLOWED)
    extra = config.get("clippy_extra", CLIPPY_EXTRA)
    flags = [*[item for name in config.get("clippy_groups", CLIPPY_GROUPS) for item in ("-W", f"clippy::{name}")], *[item for name in extra for item in ("-W", f"clippy::{name}")], *[item for name in allowed for item in ("-A", f"clippy::{name}")]]
    found: list[Finding] = []
    for directory in cargo_directories(root):
        cwd = os.path.join(root, directory)
        code, output, errors = run_tool([need("cargo"), "clippy", "--all-targets", "--message-format=json", "--", *flags], cwd, int(config.get("clippy_timeout", 1800)), cargo_environment(workdir, cwd))
        seen: set[tuple[str, str, int, int]] = set()
        found.extend(item for item in (_clippy_finding(root, cwd, line, seen) for line in output.splitlines()) if item is not None)
        if code not in (0, 101) and not found:
            raise ToolFailure(f"cargo clippy zakończył się kodem {code}: {errors.strip()[-200:]}")
    return found


def test_runner(config: dict) -> str:
    """Funkcja zwraca program testów Rust (`nextest` albo `cargo`) z pola `test_runner`; `auto` wybiera lokalny cargo-nextest, gdy jest dostępny.

    Wartość spoza TEST_RUNNERS daje ToolFailure.
    """
    chosen = str(config.get("test_runner", "auto"))
    if chosen not in TEST_RUNNERS:
        raise ToolFailure(f"pole test_runner przyjmuje {', '.join(TEST_RUNNERS)}; podano {chosen!r}")
    if chosen != "auto":
        return chosen
    try:
        return "cargo" if need("cargo-nextest").startswith(REMOTE_MARK) else "nextest"
    except ProgramMissing:
        return "cargo"


def _panic_findings(root: str, cwd: str, text: str, command: str) -> list[Finding]:
    """Zwraca ustalenia niezaliczonych testów z komunikatów paniki tekstu `text` (plik, wiersz i kolumna paniki)."""
    found = []
    for match in PANIC.finditer(text):
        path = relative(root, os.path.normpath(os.path.join(cwd, match.group("path"))))
        message = match.group("message").strip()
        kind = "assertion" if message.startswith("assertion") else "exception"
        found.append(Finding(f"test.failed.{kind}", path, int(match.group("line")), int(match.group("column")), f"test {match.group('test')} nie przeszedł: {message}",
                             "Test ma przejść; popraw kod albo oczekiwanie testu.", "tests", ECOSYSTEM, reproduction=f"{command} {match.group('test')}"))
    return found


def _doctest_findings(root: str, cwd: str, text: str) -> list[Finding]:
    """Zwraca ustalenia niezaliczonych doctestów z miejscem bloku przykładu w dokumentacji (plik i wiersz z nagłówka sekcji niepowodzenia)."""
    found = []
    for match in DOCTEST_SECTION.finditer(text):
        panic = DOCTEST_PANIC.search(match.group("body"))
        lines = [line.strip() for line in match.group("body").splitlines() if line.strip()]
        message = panic.group("message").strip() if panic else (lines[0] if lines else "przykład nie przeszedł")
        kind = "assertion" if message.startswith("assertion") else "exception"
        path = relative(root, os.path.normpath(os.path.join(cwd, match.group("path"))))
        item = match.group("item")
        found.append(Finding(f"test.failed.{kind}", path, int(match.group("line")), 1, f"doctest {item} nie przeszedł: {message}",
                             "Przykład w dokumentacji ma się wykonać; popraw kod albo przykład.", "tests", ECOSYSTEM, reproduction=f"cargo test --doc {item}"))
    return found


def _cargo_test_failures(root: str, cwd: str, directory: str, timeout: int, workdir: str) -> list[Finding]:
    """Uruchamia `cargo test` (testy i doctesty) i zwraca niezaliczone; kod inny niż 0 i 101 to ToolFailure."""
    code, output, errors = run_tool([need("cargo"), "test", "--no-fail-fast", "--quiet"], cwd, timeout, cargo_environment(workdir, cwd),
                                    test_events.cargo_reader(f"cargo:{directory}"))
    if code not in (0, 101):
        raise ToolFailure(f"cargo test zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    text = errors + output
    return _doctest_findings(root, cwd, text) + _panic_findings(root, cwd, DOCTEST_SECTION.sub("", text), "cargo test")


def _nextest_failures(root: str, cwd: str, directory: str, timeout: int, workdir: str) -> list[Finding]:
    """Uruchamia `cargo nextest run` z wynikiem JSON (libtest-json-plus) i zwraca niezaliczone testy; kod inny niż 0 i 100 to ToolFailure."""
    environment = {**cargo_environment(workdir, cwd), "CARGO": need("cargo"), "NEXTEST_EXPERIMENTAL_LIBTEST_JSON": "1"}
    arguments = [need("cargo-nextest"), "nextest", "run", "--no-fail-fast", "--no-tests=pass", "--message-format", "libtest-json-plus"]
    code, output, errors = run_tool(arguments, cwd, timeout, environment, test_events.nextest_reader(f"nextest:{directory}"))
    if code not in (0, NEXTEST_TESTS_FAILED):
        raise ToolFailure(f"cargo nextest zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    found = []
    for line in output.splitlines():
        item = test_events.json_object(line)
        if item.get("type") == "test" and item.get("event") == "failed":
            found += _panic_findings(root, cwd, f"{item.get('stdout') or ''}\n{item.get('stderr') or ''}", "cargo nextest run")
    return found


def _doctest_failures(root: str, cwd: str, directory: str, timeout: int, workdir: str) -> list[Finding]:
    """Uruchamia doctesty `cargo test --doc` (cargo-nextest ich nie wykonuje) i zwraca niezaliczone; projekt bez biblioteki nie ma doctestów."""
    code, output, errors = run_tool([need("cargo"), "test", "--doc", "--no-fail-fast", "--quiet"], cwd, timeout, cargo_environment(workdir, cwd),
                                    test_events.cargo_reader(f"cargo-doc:{directory}"))
    if code == 0 or NO_LIBRARY in errors:
        return []
    if code != 101:
        raise ToolFailure(f"cargo test --doc zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return _doctest_findings(root, cwd, errors + output)


def failed_tests(root: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia testy każdego projektu Cargo i zwraca niezaliczone z miejscem paniki (plik, wiersz, kolumna) i komunikatem.

    Z programem cargo-nextest testy działają równolegle w osobnych procesach, a doctesty osobno; bez niego testy i doctesty wykonuje `cargo test`.
    """
    runner = test_runner(config)
    timeout = int(config.get("test_timeout", 1800))
    found: list[Finding] = []
    for directory in cargo_directories(root):
        cwd = os.path.join(root, directory)
        if runner == "nextest":
            found += _nextest_failures(root, cwd, directory, timeout, workdir) + _doctest_failures(root, cwd, directory, timeout, workdir)
        else:
            found += _cargo_test_failures(root, cwd, directory, timeout, workdir)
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
        code, output, errors = run_tool(arguments, cwd, int(config.get("mutation_timeout", 3600)), cargo_environment(workdir, cwd))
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
