#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_rust_race.py
# Responsibility:   Concurrency and memory checks of Rust: tests under ThreadSanitizer and Miri for crates with unsafe code.
# Dependencies:     cargo, rustc, cargo-miri (programs of the catalog), services/git-test/src/danaco_git_test/techniques/detect_rust.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie wyścigów danych i niezdefiniowanego zachowania w Rust (obszar `race`). ThreadSanitizer: `cargo +nightly test -Zbuild-std --target <host>` z `-Zsanitizer=thread`
(wymaga źródeł biblioteki standardowej, komponentu `rust-src`); raport `WARNING: ThreadSanitizer: data race` daje ustalenie `race.data-race` z miejscem pierwszego ujęcia stosu
w repozytorium. Miri: `cargo +nightly miri test` tylko dla projektów, których pliki `.rs` zawierają `unsafe`; `error: Undefined Behavior` (także wyścig wykryty przez Miri) daje
ustalenie `race.undefined-behavior` z miejscem z wiersza `-->`. Brak komponentu `miri` zgłasza ustalenie środowiskowe `environment.miri-missing`, a nie zaliczenie. Pola
konfiguracji: `thread_sanitizer` i `miri` (domyślnie włączone), `race_timeout` (domyślnie 1800 s), `race_toolchain` (domyślnie `nightly`)."""
from __future__ import annotations

import os
import re
import subprocess

from danaco_git_test import cache
from danaco_git_test.techniques import detect_rust
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "rust"
TSAN_START = "WARNING: ThreadSanitizer:"
TSAN_KIND = re.compile(r"WARNING: ThreadSanitizer: (?P<kind>[^\n(]+)")
TSAN_ACCESS = re.compile(r"^\s+(?P<access>(?:Previous )?(?:[Rr]ead|[Ww]rite|[Aa]tomic \w+) of size \d+ at \S+ by [^\n:]+)", re.MULTILINE)
TSAN_FRAME = re.compile(r"#\d+ (?P<function>\S+) (?P<path>/[^\s:]+\.rs):(?P<line>\d+)(?::(?P<column>\d+))?")
MIRI_ERROR = re.compile(r"error: Undefined Behavior: (?P<message>[^\n]*)\n\s*--> (?P<path>[^:\n]+):(?P<line>\d+):(?P<column>\d+)")
MIRI_MISSING = ("'cargo-miri' is not installed", "no such command: `miri`", "no such command: miri")
UNSAFE = re.compile(r"\bunsafe\b")
HOST = re.compile(r"^host: (?P<host>\S+)$", re.MULTILINE)
RUNNABLE_CODES = (0, 101, 66)


def tracked_sources(root: str, directory: str) -> list[str]:
    """Funkcja zwraca pliki `.rs` projektu (śledzone przez git albo nowe) względem korzenia repozytorium."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", directory], capture_output=True, text=True, check=False)
    return [name for name in done.stdout.split("\0") if name.endswith(".rs") and "/corpus/" not in name]


def has_unsafe(root: str, directory: str) -> bool:
    """Funkcja zwraca prawdę, gdy któryś plik `.rs` projektu zawiera słowo kluczowe `unsafe` poza komentarzem wierszowym."""
    for name in tracked_sources(root, directory):
        for line in read_text(os.path.join(root, name)).splitlines():
            if UNSAFE.search(line.split("//", 1)[0]):
                return True
    return False


def repository_frame(root: str, text: str) -> tuple[str, int, int] | None:
    """Funkcja zwraca pierwsze ujęcie stosu leżące w repozytorium (bez biblioteki standardowej i rejestru crates) jako (ścieżka względna, wiersz, kolumna)."""
    real = os.path.realpath(root)
    for match in TSAN_FRAME.finditer(text):
        path = match.group("path")
        if os.path.realpath(path).startswith(real + os.sep) and "/.cargo/" not in path and "/rustlib/" not in path:
            return relative(root, path), int(match.group("line")), int(match.group("column") or 1)
    return None


def thread_sanitizer_findings(root: str, directory: str, output: str) -> list[Finding]:
    """Funkcja zwraca ustalenia z raportów ThreadSanitizer w wyjściu testów: jedno na raport, z miejscem pierwszego ujęcia w repozytorium."""
    found = []
    for chunk in output.split(TSAN_START)[1:]:
        kind = TSAN_KIND.match(TSAN_START + chunk)
        report = chunk.split("==================", 1)[0]
        frame = repository_frame(root, report) or (directory, 0, 0)
        accesses = [match.group("access").strip() for match in TSAN_ACCESS.finditer(report)]
        found.append(Finding("race.data-race", frame[0], frame[1], frame[2], f"ThreadSanitizer: {(kind.group('kind') if kind else 'data race').strip()}: " + "; ".join(accesses[:2]),
                             "Zsynchronizuj dostęp (Mutex, RwLock, kanał albo typ atomowy) do współdzielonej zmiennej.", "race", ECOSYSTEM,
                             reproduction="RUSTFLAGS=-Zsanitizer=thread cargo +nightly test -Zbuild-std --target <host>"))
    return found


def miri_findings(root: str, directory: str, output: str) -> list[Finding]:
    """Funkcja zwraca ustalenia o niezdefiniowanym zachowaniu zgłoszonym przez Miri, z miejscem z wiersza `-->`."""
    return [Finding("race.undefined-behavior", relative(root, os.path.normpath(os.path.join(root, directory, match.group("path")))), int(match.group("line")), int(match.group("column")),
                    f"Miri: niezdefiniowane zachowanie: {match.group('message')}", "Usuń niezdefiniowane zachowanie w bloku `unsafe` (poprawny wskaźnik, wyrównanie, czas życia, synchronizacja).",
                    "race", ECOSYSTEM, reproduction="cargo +nightly miri test") for match in MIRI_ERROR.finditer(output)]


def host_triple(toolchain: str, cwd: str) -> str:
    """Funkcja zwraca potrójną nazwę platformy łańcucha narzędzi (`rustc -vV`), potrzebną dla `-Zbuild-std`."""
    code, output, errors = run_tool([need("rustc"), f"+{toolchain}", "-vV"], cwd, 120)
    match = HOST.search(output)
    if code != 0 or not match:
        raise ToolFailure(f"rustc -vV zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return match.group("host")


def sanitizer_run(root: str, directory: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia testy projektu pod ThreadSanitizer (osobny katalog budowy, bo flagi różnią się od zwykłych) i zwraca wyścigi danych."""
    cwd = os.path.join(root, directory)
    toolchain = str(config.get("race_toolchain", "nightly"))
    environment = {**detect_rust.cargo_environment(workdir), "CARGO_TARGET_DIR": cache.path("cargo-tsan", os.path.join(workdir, "cargo-tsan")), "RUSTFLAGS": "-Zsanitizer=thread",
                   "RUSTDOCFLAGS": "-Zsanitizer=thread", "TSAN_OPTIONS": "halt_on_error=0"}
    arguments = [need("cargo"), f"+{toolchain}", "test", "-Zbuild-std", "--target", host_triple(toolchain, cwd), "--no-fail-fast", "--quiet", "--lib", "--tests"]
    code, output, errors = run_tool(arguments, cwd, int(config.get("race_timeout", 1800)), environment)
    found = thread_sanitizer_findings(root, directory, errors + "\n" + output)
    if code not in RUNNABLE_CODES and not found:
        raise ToolFailure(f"cargo test pod ThreadSanitizer zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return found


def miri_run(root: str, directory: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia testy projektu z `unsafe` pod Miri i zwraca niezdefiniowane zachowanie; brak komponentu miri daje ustalenie środowiskowe."""
    cwd = os.path.join(root, directory)
    toolchain = str(config.get("race_toolchain", "nightly"))
    code, output, errors = run_tool([need("cargo"), f"+{toolchain}", "miri", "test", "--no-fail-fast"], cwd, int(config.get("race_timeout", 1800)), detect_rust.cargo_environment(workdir, cwd))
    text = errors + "\n" + output
    if any(mark in text for mark in MIRI_MISSING):
        return [Finding("environment.miri-missing", directory, 0, 0, f"komponent miri nie jest zainstalowany w łańcuchu narzędzi {toolchain}, więc testy `unsafe` są niesprawdzone",
                        f"Zainstaluj go poleceniem `rustup component add --toolchain {toolchain} miri`.", "race", ECOSYSTEM)]
    found = miri_findings(root, directory, text)
    if code not in (0, 101) and not found:
        raise ToolFailure(f"cargo miri test zakończył się kodem {code}: {text.strip()[-200:]}")
    return found


def race_tests(root: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca wyścigi danych (ThreadSanitizer) i niezdefiniowane zachowanie (Miri, projekty z `unsafe`) wszystkich projektów Cargo repozytorium."""
    found: list[Finding] = []
    for directory in detect_rust.cargo_directories(root):
        if config.get("thread_sanitizer", True):
            found += sanitizer_run(root, directory, config, workdir)
        if config.get("miri", True) and has_unsafe(root, directory):
            found += miri_run(root, directory, config, workdir)
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
