#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/suites.py
# Responsibility:   Registry of the own rules of the language suites and their execution on the files of a repository.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/python_suite.py, services/git-test/src/danaco_git_test/techniques/languages/typescript_suite.py, services/git-test/src/danaco_git_test/techniques/languages/go_flow.py, services/git-test/src/danaco_git_test/techniques/languages/rust_flow.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr własnych reguł zestawów językowych: dla każdego rozszerzenia funkcja analizująca tekst pliku. Wykonanie czyta pliki repozytorium i zwraca ustalenia;
plik nieczytelny daje ustalenie `suite.unreadable`, a nie pominięcie."""
from __future__ import annotations

import os
from collections.abc import Callable

from danaco_git_test.techniques.compat import Finding, read_text
from danaco_git_test.techniques.languages import csharp_rules, go_flow, go_rules, kotlin_rules, python_suite, rust_flow, rust_rules, shell_rules, sql_rules, typescript_suite

Analyzer = Callable[[str, str], list[Finding]]


def chain(*analyzers: Analyzer) -> Analyzer:
    """Funkcja zwraca analizator, który wykonuje podane analizatory po kolei i zwraca ich ustalenia razem, posortowane po wierszu, kolumnie i regule."""
    def analyze(path: str, text: str) -> list[Finding]:
        """Funkcja zwraca ustalenia wszystkich analizatorów łańcucha dla tekstu pliku."""
        return sorted([item for analyzer in analyzers for item in analyzer(path, text)], key=lambda item: (item.line, item.column, item.rule))
    return analyze


ANALYZERS: dict[str, Analyzer] = {".py": python_suite.analyze_source, ".go": chain(go_rules.analyze_source, go_flow.analyze_source), ".sh": shell_rules.analyze_source, ".sql": sql_rules.analyze_source, ".kt": kotlin_rules.analyze_source, ".kts": kotlin_rules.analyze_source, ".cs": csharp_rules.analyze_source, ".bash": shell_rules.analyze_source, ".rs": chain(rust_rules.analyze_source, rust_flow.analyze_source), **{extension: typescript_suite.analyze_source for extension in (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")}}


def analyze_files(root: str, files: list[str]) -> list[Finding]:
    """Funkcja wykonuje własne reguły zestawów dla plików repozytorium i zwraca ustalenia posortowane po miejscu."""
    found: list[Finding] = []
    for name in files:
        analyzer = ANALYZERS.get(os.path.splitext(name)[1])
        if analyzer is None:
            continue
        try:
            text = read_text(os.path.join(root, name))
        except OSError as error:
            found.append(Finding("suite.unreadable", name, 1, 0, f"plik nie daje się odczytać: {error}.", "Napraw uprawnienia albo usuń plik z repozytorium.", "suites", "repository"))
            continue
        found += analyzer(name, text)
    return sorted(found, key=lambda item: (item.path, item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
