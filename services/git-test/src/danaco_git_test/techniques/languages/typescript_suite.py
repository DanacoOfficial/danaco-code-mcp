#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/typescript_suite.py
# Responsibility:   Complete TypeScript suite: the base rules together with the concurrency and performance rules.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/typescript_rules.py, services/git-test/src/danaco_git_test/techniques/languages/typescript_flow.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pełny zestaw reguł TypeScript i JavaScript: reguły podstawowe (`typescript_rules`) oraz reguły współbieżności i wydajności (`typescript_flow`) dla jednego pliku."""
from __future__ import annotations

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages import typescript_flow, typescript_rules


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł TypeScript dla tekstu pliku, posortowane po wierszu, kolumnie i regule."""
    found = typescript_rules.analyze_source(path, text) + typescript_flow.analyze_source(path, text)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
