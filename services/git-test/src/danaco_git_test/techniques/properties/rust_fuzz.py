#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/rust_fuzz.py
# Responsibility:   Rust fuzzing: runs the cargo-fuzz targets of the repository with a time limit and reports crashes with the saved reproducing input.
# Dependencies:     cargo, cargo-fuzz (programs of the catalog), services/git-test/src/danaco_git_test/techniques/detect_rust.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Fuzzing Rust dla obszaru `properties`: cele `cargo fuzz` z katalogu `fuzz/fuzz_targets/<cel>.rs` projektu Cargo. Każdy cel działa `fuzz_seconds` sekund (domyślnie 5)
na łańcuchu narzędzi `fuzz_toolchain` (domyślnie `nightly`, którego wymaga cargo-fuzz). Korpus roboczy i pliki awarii trafiają do katalogu roboczego przebiegu
(`-artifact_prefix` libFuzzera i korpus podany jawnie; korpus projektu `fuzz/corpus/<cel>` jest tylko odczytywany), a katalogi, które cargo-fuzz zakłada w drzewie
projektu, są usuwane, gdy przed przebiegiem ich nie było i zostały puste.

Awarię rozpoznaje kod 77 libFuzzera, niezerowy kod cargo-fuzz z wierszem `Failing input`, komunikatem `deadly signal`, paniką albo nowym plikiem `crash-*`,
`oom-*`, `timeout-*` lub `leak-*`. Awaria daje ustalenie `properties.fuzz-crash` z miejscem paniki, celem, wejściem (tekst albo bajty szesnastkowo) i poleceniem
odtworzenia. Inny niezerowy kod to ToolFailure. Testy właściwości proptest są zwykłymi testami i wykonuje je obszar `tests`."""
from __future__ import annotations

import os
import re

from danaco_git_test.techniques import detect_rust
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, relative, run_tool

ECOSYSTEM = "rust"
TARGET_FILE = re.compile(r"^(?P<project>.*?)/?fuzz/fuzz_targets/(?P<name>[^/]+)\.rs$")
ARTIFACT = re.compile(r"(?:Failing input:|Test unit written to)\s+(?P<path>\S+)")
CRASH_MARKERS = ("deadly signal", "panicked at", "ERROR: libFuzzer", "SUMMARY: libFuzzer", "==ERROR:", "Failing input:")
CRASH_PREFIXES = ("crash-", "oom-", "timeout-", "leak-", "slow-unit-")
CRASH_CODE = 77
DEFAULT_SECONDS = 5
INPUT_PREVIEW = 200


def fuzz_targets(names: list[str]) -> list[tuple[str, str]]:
    """Funkcja zwraca cele cargo-fuzz jako pary (katalog projektu, nazwa celu); katalog projektu to katalog z podkatalogiem `fuzz`."""
    found = []
    for name in sorted(names):
        match = TARGET_FILE.match(name)
        if match:
            found.append((match.group("project") or ".", match.group("name")))
    return found


def describe_input(path: str) -> str:
    """Funkcja zwraca treść pliku z wejściem awarii: tekst w cudzysłowie (gdy to UTF-8 bez znaków sterujących) albo bajty szesnastkowo, skrócone do INPUT_PREVIEW bajtów."""
    try:
        with open(path, "rb") as stream:
            data = stream.read(INPUT_PREVIEW + 1)
    except OSError:
        return ""
    more = "…" if len(data) > INPUT_PREVIEW else ""
    data = data[:INPUT_PREVIEW]
    try:
        text = data.decode("utf-8")
        if all(char.isprintable() or char in "\n\t" for char in text):
            return repr(text) + more
    except UnicodeDecodeError:
        pass
    return "bajty " + data.hex(" ") + more


def resolve_artifact(root: str, project: str, output: str, given: str = "") -> str:
    """Funkcja zwraca bezwzględną ścieżkę pliku awarii: podaną albo z wiersza `Failing input` wyjścia (pusty napis, gdy żadnej nie ma)."""
    artifact = ARTIFACT.search(output)
    path = given or (artifact.group("path") if artifact else "")
    if not path or os.path.isabs(path):
        return path
    direct = os.path.join(root, project, path)
    return os.path.normpath(direct if os.path.exists(direct) else os.path.join(root, project, "fuzz", path))


def crash_place(root: str, project: str, target: str, output: str) -> tuple[str, int, int, str]:
    """Funkcja zwraca miejsce i przyczynę awarii: plik, wiersz i kolumnę paniki, a bez paniki plik celu i komunikat libFuzzera."""
    panic = detect_rust.PANIC.search(output)
    if panic:
        candidates = [relative(root, os.path.normpath(os.path.join(root, project, *parts, panic.group("path")))) for parts in ((), ("fuzz",))]
        path = next((item for item in candidates if os.path.isfile(os.path.join(root, item))), candidates[0])
        return path, int(panic.group("line")), int(panic.group("column")), panic.group("message")
    fallback = f"{project}/fuzz/fuzz_targets/{target}.rs".lstrip("./") if project != "." else f"fuzz/fuzz_targets/{target}.rs"
    signal = re.search(r"(deadly signal|ERROR: libFuzzer: [^\n]+|==ERROR: [^\n]+)", output)
    return fallback, 1, 1, signal.group(1) if signal else "proces fuzzujący zakończył się awarią"


def crash_finding(root: str, project: str, target: str, output: str, artifact_path: str = "") -> Finding:
    """Funkcja zwraca ustalenie o awarii celu: miejsce paniki, komunikat, wejście odtwarzające (treść pliku awarii) i polecenie odtworzenia."""
    artifact_path = resolve_artifact(root, project, output, artifact_path)
    path, line, column, reason = crash_place(root, project, target, output)
    content = describe_input(artifact_path) if artifact_path else ""
    where = f" Wejście: {content} (plik {artifact_path})." if content else (f" Wejście zapisane w {artifact_path}." if artifact_path else "")
    reproduction = f"cd {os.path.join(root, project)} && cargo +nightly fuzz run {target} {artifact_path}" if artifact_path else f"cargo +nightly fuzz run {target}"
    return Finding("properties.fuzz-crash", path, line, column, f"fuzzing celu {target} znalazł awarię: {reason}.{where}",
                   "Obsłuż taki przypadek (zwróć błąd zamiast paniki) albo ogranicz wejście celu; po poprawce dodaj wejście do korpusu jako test regresji.",
                   "properties", ECOSYSTEM, reproduction=reproduction)


def _new_crash_files(directory: str) -> list[str]:
    """Funkcja zwraca pliki awarii libFuzzera z katalogu (od najnowszego)."""
    if not os.path.isdir(directory):
        return []
    found = [os.path.join(directory, name) for name in os.listdir(directory) if name.startswith(CRASH_PREFIXES)]
    return sorted(found, key=os.path.getmtime, reverse=True)


def _remove_created(paths: list[str], existed: set[str]) -> None:
    """Funkcja usuwa katalogi utworzone przez cargo-fuzz w drzewie projektu, gdy przed przebiegiem ich nie było i są puste (także puste katalogi nadrzędne do `fuzz`)."""
    for path in sorted(paths, key=len, reverse=True):
        current = path
        while current not in existed and os.path.isdir(current) and not os.listdir(current) and os.path.basename(current) != "fuzz":
            os.rmdir(current)
            current = os.path.dirname(current)


def fuzz_arguments(project: str, target: str, config: dict, workdir: str, seeds: list[str]) -> tuple[list[str], str]:
    """Funkcja zwraca argumenty polecenia `cargo fuzz run` celu i katalog plików awarii; korpus roboczy i pliki awarii leżą w katalogu roboczym przebiegu."""
    corpus, artifacts = (os.path.join(workdir, "fuzz", project.replace("/", "_"), target, kind) for kind in ("corpus", "artifacts"))
    os.makedirs(corpus, exist_ok=True)
    os.makedirs(artifacts, exist_ok=True)
    arguments = [need("cargo"), f"+{config.get('fuzz_toolchain', 'nightly')}", "fuzz", "run", target, corpus, *seeds, "--",
                 f"-max_total_time={int(config.get('fuzz_seconds', DEFAULT_SECONDS))}", f"-artifact_prefix={artifacts}{os.sep}"]
    return arguments, artifacts


def fuzz_target(root: str, project: str, target: str, config: dict, workdir: str) -> Finding | None:
    """Funkcja uruchamia jeden cel cargo-fuzz z korpusem i plikami awarii w katalogu roboczym i zwraca ustalenie o awarii albo None.

    Katalogi, które cargo-fuzz zakłada w drzewie projektu, funkcja usuwa, gdy przed przebiegiem ich nie było; inny niezerowy kod bez awarii to ToolFailure."""
    project_dir = os.path.join(root, project)
    tree_dirs = [os.path.join(project_dir, "fuzz", kind, target) for kind in ("artifacts", "corpus")]
    tree_dirs += [os.path.dirname(item) for item in tree_dirs]
    existed = {item for item in tree_dirs if os.path.isdir(item)}
    arguments, artifacts = fuzz_arguments(project, target, config, workdir, [item for item in (tree_dirs[1],) if item in existed])
    try:
        code, output, errors = run_tool(arguments, project_dir, int(config.get("fuzz_timeout", 900)), detect_rust.cargo_environment(workdir, project_dir))
    finally:
        _remove_created(tree_dirs, existed)
    combined = errors + "\n" + output
    crashes = _new_crash_files(artifacts)
    if code == CRASH_CODE or (code != 0 and (crashes or any(marker in combined for marker in CRASH_MARKERS))):
        return crash_finding(root, project, target, combined, crashes[0] if crashes else "")
    if code != 0:
        raise ToolFailure(f"cargo fuzz run {target} zakończył się kodem {code}: {(errors or output).strip()[-400:]}")
    return None


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia cele cargo-fuzz z limitem czasu i zwraca ustalenia o awariach; brak celów daje pustą listę, a brak cargo-fuzz ProgramMissing."""
    items = fuzz_targets(names)
    if not items:
        return []
    need("cargo-fuzz")
    return [item for project, target in items for item in [fuzz_target(root, project, target, config, workdir)] if item is not None]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
