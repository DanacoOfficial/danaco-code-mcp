#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/typescript_fuzz.py
# Responsibility:   TypeScript property tests: generates a fast-check test of exported pure functions with simple parameters and reports the counterexamples.
# Dependencies:     vitest, fast-check (packages of the project), services/git-test/src/danaco_git_test/techniques/detect_js.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy właściwości TypeScript (fast-check) dla obszaru `properties`. Dla pakietu z zależnością `fast-check` w `package.json` moduł generuje plik testowy
`zz-git-test-fuzz.test.ts` w katalogu pakietu (usuwany po przebiegu, także po błędzie) z jedną właściwością na eksportowaną funkcję o parametrach prostych
(string, number, boolean, string[], number[]), bez `throw`, wejścia-wyjścia i dostępu do środowiska w ciele. Właściwość zawodzi, gdy funkcja zgłasza wyjątek dla wygenerowanych
danych. Liczba przebiegów właściwości to `fuzz_runs` (domyślnie 100). Reguła: `properties.fuzz-crash` z kontrprzykładem, ziarnem i ścieżką odtwarzającą."""
from __future__ import annotations

import os
import re

from danaco_git_test.techniques import detect_js
from danaco_git_test.techniques.compat import Finding, read_text, relative

ECOSYSTEM = "typescript"
GENERATED_FILE = "zz-git-test-fuzz.test.ts"
EXPORTED = re.compile(r"^export (?:function (?P<name>[A-Za-z_]\w*)\((?P<params>[^)]*)\)(?:\s*:\s*[^{=]+)?\s*\{|const (?P<arrow>[A-Za-z_]\w*)\s*=\s*\((?P<arrow_params>[^)]*)\)(?:\s*:\s*[^=]+)?\s*=>\s*\{)", re.MULTILINE)
IMPURE = re.compile(r"\bthrow\b|\bprocess\.|\bfetch\(|\bdocument\.|\bwindow\.|\brequire\(|\bimport\(|\bfs\.|\bconsole\.|Math\.random|Date\.now|new Date\(")
ARBITRARIES = {"string": "fc.string()", "number": "fc.integer({ min: -1000000, max: 1000000 })", "boolean": "fc.boolean()", "string[]": "fc.array(fc.string(), { maxLength: 8 })",
               "number[]": "fc.array(fc.integer(), { maxLength: 8 })"}
COUNTEREXAMPLE = re.compile(r"Counterexample: (?P<value>.*)")
SEED = re.compile(r"seed: (?P<seed>-?\d+)")
SEED_PATH = re.compile(r'path: "(?P<path>[^"]*)"')
ERROR = re.compile(r"Got (?:error|\w+Error): (?P<message>.*)")
DEFAULT_RUNS = 100


def arbitraries(params: str) -> list[str] | None:
    """Funkcja zwraca generatory fast-check parametrów w kolejności (None, gdy parametr nie ma typu prostego, jest opcjonalny albo funkcja nie ma parametrów)."""
    found = []
    for part in (item.strip() for item in params.split(",") if item.strip()):
        kind = part.split(":", 1)[1].strip() if ":" in part and "?" not in part.split(":", 1)[0] else ""
        if kind not in ARBITRARIES:
            return None
        found.append(ARBITRARIES[kind])
    return found or None


def candidates(root: str, directory: str, names: list[str]) -> list[tuple[str, str, int, list[str]]]:
    """Funkcja zwraca kandydatów pakietu jako krotki (plik, funkcja, wiersz, generatory): eksportowane funkcje czyste o parametrach prostych."""
    prefix = "" if directory == "." else directory + "/"
    found = []
    for name in sorted(item for item in detect_js.source_files(root, names) if item.startswith(prefix) and not detect_js.is_test_path(item) and item.endswith((".ts", ".tsx"))):
        text = read_text(os.path.join(root, name))
        for match in EXPORTED.finditer(text):
            function, params = (match.group("name"), match.group("params")) if match.group("name") else (match.group("arrow"), match.group("arrow_params"))
            body, _ = detect_js.block_body(text, match.end() - 1)
            generators = arbitraries(params)
            if generators and not IMPURE.search(body):
                found.append((name, function, text.count("\n", 0, match.start()) + 1, generators))
    return found


def generated_source(directory: str, items: list[tuple[str, str, int, list[str]]], runs: int) -> str:
    """Funkcja zwraca plik testowy vitest z właściwością fast-check na każdą funkcję; tytuł testu to `<plik>::<funkcja>`."""
    lines = ['import fc from "fast-check";', 'import { test } from "vitest";']
    modules = {name: index for index, name in enumerate(dict.fromkeys(item[0] for item in items))}
    for name, index in modules.items():
        target = os.path.splitext(os.path.relpath(name, directory))[0]
        lines.append(f'import * as m{index} from "./{target}";')
    for name, function, _line, generators in items:
        names = ", ".join(f"a{index}" for index in range(len(generators)))
        lines += [f'test("{name}::{function}", () => {{', f"  fc.assert(fc.property({', '.join(generators)}, ({names}) => {{ m{modules[name]}.{function}({names}); }}), {{ numRuns: {runs} }});", "});"]
    return "\n".join(lines) + "\n"


def case_finding(root: str, case: dict, places: dict[str, tuple[str, int]]) -> Finding:
    """Funkcja zwraca ustalenie o niezaliczonej właściwości: miejsce funkcji, błąd, kontrprzykład oraz ziarno i ścieżka odtwarzająca."""
    message = (case.get("failureMessages") or [""])[0]
    path, line = places.get(case.get("title", ""), (relative(root, case.get("title", "").split("::")[0]), 1))
    counter, seed, trail, error = (pattern.search(message) for pattern in (COUNTEREXAMPLE, SEED, SEED_PATH, ERROR))
    reason = error.group("message") if error else (message.splitlines()[0] if message else "właściwość zawiodła")
    example = f" Kontrprzykład: {counter.group('value')}." if counter else ""
    reproduction = f"fc.assert(property, {{ seed: {seed.group('seed')}, path: \"{trail.group('path') if trail else ''}\" }})" if seed else ""
    return Finding("properties.fuzz-crash", path, line, 1, f"fast-check znalazł dane, dla których {case.get('title', '').split('::')[-1]} zgłasza błąd: {reason}.{example}",
                   "Obsłuż taki przypadek (zwróć wynik zamiast wyjątku) albo opisz warunek wstępny i ogranicz wejście.", "properties", ECOSYSTEM, reproduction=reproduction)


def analyze_project(root: str, directory: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja generuje i uruchamia test właściwości jednego pakietu, a po przebiegu usuwa plik generowany."""
    items = candidates(root, directory, names)
    if not items:
        return []
    target = os.path.join(root, directory, GENERATED_FILE)
    with open(target, "w", encoding="utf-8") as stream:
        stream.write(generated_source(directory, items, int(config.get("fuzz_runs", DEFAULT_RUNS))))
    try:
        report = detect_js.vitest_report(root, directory, {**config, "vitest_arguments": [GENERATED_FILE]}, workdir)
    finally:
        os.remove(target)
    places = {f"{name}::{function}": (name, line) for name, function, line, _ in items}
    cases = [case for suite in (report or {}).get("testResults", []) for case in suite.get("assertionResults", []) if case.get("status") == "failed"]
    return [case_finding(root, case, places) for case in cases]


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca ustalenia testów właściwości pakietów z zależnością `fast-check`; repozytorium bez takiego pakietu daje pustą listę."""
    directories = sorted({os.path.dirname(name) or "." for name in names if os.path.basename(name) == "package.json" and "node_modules/" not in name})
    found: list[Finding] = []
    for directory in directories:
        if '"fast-check"' in read_text(os.path.join(root, directory, "package.json")):
            found += analyze_project(root, directory, names, config, workdir)
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
