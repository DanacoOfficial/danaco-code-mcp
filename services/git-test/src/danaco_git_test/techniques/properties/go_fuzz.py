#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/go_fuzz.py
# Responsibility:   Native Go fuzzing: runs Fuzz targets of the repository and generated targets of exported functions with simple parameters, with a time limit.
# Dependencies:     go (program of the catalog), services/git-test/src/danaco_git_test/techniques/detect_go.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Fuzzing natywny Go dla obszaru `properties`. Cele: funkcje `Fuzz*(f *testing.F)` z plików `_test.go` oraz cele generowane dla eksportowanych funkcji, których wszystkie
parametry mają typ prosty (string, []byte, bool, int, uint, float64 i warianty). Cel generowany powstaje w pliku overlay (`go test -overlay`), więc drzewo repozytorium
nie zmienia się; wejście, które wywołuje awarię, zapisuje sam `go test` w `testdata/fuzz/<cel>/` pakietu i jest podane w ustaleniu. Czas jednego celu to `fuzz_seconds`
(domyślnie 5 s), największa liczba celów to `fuzz_targets` (domyślnie 20). Reguła: `properties.fuzz-crash` (panika, niezaliczona asercja albo zawieszenie procesu fuzzującego)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from danaco_git_test.techniques import detect_go
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "go"
FUZZ_FUNCTION = re.compile(r"^func (?P<name>Fuzz\w*)\(\w+ \*testing\.F\) \{", re.MULTILINE)
EXPORTED = re.compile(r"^func (?P<name>[A-Z]\w*)\((?P<params>[^)]*)\)", re.MULTILINE)
PACKAGE = re.compile(r"^package (\w+)", re.MULTILINE)
PANIC = re.compile(r"^\s*(?:testing\.go:\d+: )?panic: (?P<message>.*)$", re.MULTILINE)
INPUT = re.compile(r"Failing input written to (?P<path>\S+)")
FAILURE = re.compile(r"^\s*(?:--- FAIL: .*|fuzzing process hung or terminated unexpectedly.*)$", re.MULTILINE)
SEEDS = {"string": '""', "[]byte": '[]byte("")', "bool": "false", "int": "0", "int8": "0", "int16": "0", "int32": "0", "int64": "0", "uint": "0", "uint8": "0", "uint16": "0",
         "uint32": "0", "uint64": "0", "float32": "0", "float64": "0", "byte": "0", "rune": "0"}
GENERATED_FILE = "zz_git_test_fuzz_test.go"
GENERATED_PREFIX = "FuzzGitTest"
DEFAULT_SECONDS = 5
DEFAULT_TARGETS = 20


@dataclass
class Target:
    """Klasa Target opisuje cel fuzzingu: katalog pakietu, nazwę celu, miejsce definicji i (dla celu generowanego) wywoływaną funkcję z typami parametrów."""

    directory: str
    name: str
    path: str
    line: int
    package: str = ""
    function: str = ""
    types: tuple[str, ...] = ()

    @property
    def generated(self) -> bool:
        """Zwraca prawdę dla celu generowanego (bez własnej funkcji `Fuzz` w repozytorium)."""
        return bool(self.function)


def parameter_types(params: str) -> tuple[str, ...] | None:
    """Funkcja zwraca typy parametrów w kolejności (None, gdy któryś typ nie jest prosty, parametr jest wariadyczny albo funkcja nie ma parametrów)."""
    parts = [part.strip() for part in params.split(",") if part.strip()]
    if not parts:
        return None
    named = any(" " in part for part in parts)
    types: list[str] = []
    pending = 0
    for part in parts:
        if not named:
            types.append(part)
        elif " " in part:
            types += [part.split(None, 1)[1].strip()] * (pending + 1)
            pending = 0
        else:
            pending += 1
    return tuple(types) if not pending and all(item in SEEDS for item in types) else None


def line_of(text: str, position: int) -> int:
    """Funkcja zwraca numer wiersza (od 1) pozycji w tekście."""
    return text.count("\n", 0, position) + 1


def targets(root: str, names: list[str]) -> list[Target]:
    """Funkcja zwraca cele fuzzingu: własne funkcje `Fuzz*` z plików testów, a następnie generowane cele eksportowanych funkcji pakietów bez własnego celu."""
    own: list[Target] = []
    generated: list[Target] = []
    for name in sorted(item for item in names if item.endswith(".go") and os.path.isfile(os.path.join(root, item))):
        text = read_text(os.path.join(root, name))
        directory = os.path.dirname(name) or "."
        if name.endswith("_test.go"):
            own += [Target(directory, match.group("name"), name, line_of(text, match.start())) for match in FUZZ_FUNCTION.finditer(text)]
            continue
        package = PACKAGE.search(text)
        if package is None:
            continue
        for match in EXPORTED.finditer(text):
            types = parameter_types(match.group("params"))
            if types:
                generated.append(Target(directory, GENERATED_PREFIX + match.group("name"), name, line_of(text, match.start()), package.group(1), match.group("name"), types))
    covered = {item.directory for item in own}
    return own + [item for item in generated if item.directory not in covered]


def generated_source(package: str, items: list[Target]) -> str:
    """Funkcja zwraca plik testowy Go z celem fuzzingu na każdą funkcję pakietu (ziarno z wartościami zerowymi, wywołanie funkcji z losowymi argumentami)."""
    lines = [f"package {package}", "", 'import "testing"', ""]
    for item in items:
        arguments = ", ".join(f"a{index} {kind}" for index, kind in enumerate(item.types))
        call = ", ".join(f"a{index}" for index in range(len(item.types)))
        seed = ", ".join(SEEDS[kind] for kind in item.types)
        lines += [f"func {item.name}(f *testing.F) {{", f"\tf.Add({seed})", f"\tf.Fuzz(func(t *testing.T, {arguments}) {{", f"\t\t{item.function}({call})", "\t})", "}", ""]
    return "\n".join(lines)


def write_overlay(root: str, workdir: str, directory: str, source: str) -> str:
    """Funkcja zapisuje plik overlay `go test -overlay` z wygenerowanym plikiem testowym pakietu i zwraca jego ścieżkę."""
    base = os.path.join(workdir, "go-fuzz-" + directory.replace("/", "_").replace(".", "root"))
    os.makedirs(base, exist_ok=True)
    generated = os.path.join(base, GENERATED_FILE)
    with open(generated, "w", encoding="utf-8") as stream:
        stream.write(source)
    overlay = os.path.join(base, "overlay.json")
    with open(overlay, "w", encoding="utf-8") as stream:
        json.dump({"Replace": {os.path.normpath(os.path.join(os.path.realpath(root), directory, GENERATED_FILE)): generated}}, stream)
    return overlay


def first_frame(root: str, output: str) -> tuple[str, int] | None:
    """Funkcja zwraca pierwsze ujęcie stosu leżące w repozytorium (poza plikiem wygenerowanym) jako (ścieżka względna, wiersz)."""
    real = os.path.realpath(root)
    for row in output.splitlines():
        match = detect_go.FRAME.match(row)
        if match and os.path.realpath(match.group("path")).startswith(real + os.sep) and "/pkg/mod/" not in match.group("path") and not match.group("path").endswith(GENERATED_FILE):
            return relative(root, match.group("path")), int(match.group("line"))
    return None


def crash_finding(root: str, item: Target, output: str, package_argument: str) -> Finding:
    """Funkcja zwraca ustalenie o awarii celu: miejsce z pierwszego ujęcia stosu, komunikat paniki i zapisane wejście odtwarzające."""
    panic = PANIC.search(output)
    failure = FAILURE.search(output)
    reason = panic.group("message") if panic else (failure.group(0).strip() if failure else "cel fuzzingu zakończył się niepowodzeniem")
    frame = first_frame(root, output)
    path, line = frame if frame else (item.path, item.line)
    saved = INPUT.search(output)
    where = f" Wejście zapisane w {saved.group('path')}." if saved else ""
    reproduction = f"go test -run '{item.name}/{os.path.basename(saved.group('path'))}' {package_argument}" if saved and not item.generated else ""
    return Finding("properties.fuzz-crash", path, line, 0, f"fuzzing {item.name} ({item.package or 'pakiet'}) znalazł awarię: {reason}.{where}",
                   "Obsłuż taki przypadek w funkcji (zwróć błąd zamiast paniki) albo opisz warunek wstępny i ogranicz wejście.", "properties", ECOSYSTEM, reproduction=reproduction)


def run_target(root: str, module: str, item: Target, overlay: str | None, config: dict, workdir: str) -> Finding | None:
    """Funkcja uruchamia jeden cel fuzzingu i zwraca ustalenie o awarii (None, gdy cel przeszedł); błąd budowy pakietu to ToolFailure."""
    package_argument = "./" + os.path.relpath(item.directory, module) if item.directory != module else "./"
    arguments = [need("go"), "test", *([f"-overlay={overlay}"] if overlay else []), "-run", "^$", "-fuzz", f"^{item.name}$", f"-fuzztime={int(config.get('fuzz_seconds', DEFAULT_SECONDS))}s",
                 "-count=1", package_argument]
    code, output, errors = run_tool(arguments, os.path.join(root, module), int(config.get("fuzz_timeout", 600)), detect_go.go_environment(workdir))
    text = output + "\n" + errors
    if code == 0:
        return None
    if "[build failed]" in text or "[setup failed]" in text or "no Go files" in text:
        raise ToolFailure(f"go test -fuzz {item.name} nie zbudował pakietu: {text.strip()[-200:]}")
    return crash_finding(root, item, text, package_argument)


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia cele fuzzingu każdego modułu Go z limitem czasu i zwraca ustalenia o awariach; brak celów daje pustą listę."""
    chosen = targets(root, names)[:int(config.get("fuzz_targets", DEFAULT_TARGETS))]
    found: list[Finding] = []
    for module in detect_go.modules(root):
        prefix = "" if module == "." else module + "/"
        items = [item for item in chosen if item.directory == module or item.directory.startswith(prefix)]
        overlays: dict[str, str] = {}
        for item in items:
            if item.generated and item.directory not in overlays:
                group = [other for other in items if other.directory == item.directory and other.generated]
                overlays[item.directory] = write_overlay(root, workdir, item.directory, generated_source(item.package, group))
            result = run_target(root, module, item, overlays.get(item.directory), config, workdir)
            if result:
                found.append(result)
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
