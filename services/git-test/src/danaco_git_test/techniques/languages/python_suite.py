#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/python_suite.py
# Responsibility:   Complete Python suite: the base rules, the concurrency rules and the performance rules over one syntax tree.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/python_rules.py, services/git-test/src/danaco_git_test/techniques/languages/python_concurrency.py, services/git-test/src/danaco_git_test/techniques/languages/python_performance.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pełny zestaw reguł Pythona: reguły podstawowe (`python_rules`), reguły współbieżności (`python_concurrency`) i reguły wydajności (`python_performance`) dla jednego pliku.
Plik z błędem składni daje wyłącznie ustalenie `python.syntax-error`."""
from __future__ import annotations

import ast

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages import python_concurrency, python_performance, python_rules


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł Pythona dla tekstu pliku, posortowane po wierszu, kolumnie i regule."""
    found = python_rules.analyze_source(path, text)
    if any(item.rule == "python.syntax-error" for item in found):
        return found
    tree = ast.parse(text, filename=path)
    found += python_concurrency.analyze_tree(path, tree) + python_performance.analyze_tree(path, tree)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
