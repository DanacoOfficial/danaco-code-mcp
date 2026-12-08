# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/changed_lines.py
# Responsibility:   Reads the lines changed in the git index and narrows the findings of function-level rules in the staged scope to functions with changed lines.
# Dependencies:     danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zawężenie reguł funkcji do zmian w zakresie `staged` (hak pre-commit).

Reguły dotyczące całej funkcji albo klasy (`structure.function-length`, `structure.complexity`, `comments.*`, `hollow.*`) zgłaszają w zakresie `staged`
tylko funkcje, których wiersze od nagłówka do `end_line` obejmują wiersz dodany albo zmieniony w indeksie. Plik nowy jest sprawdzany w całości, a plik
przeniesiony bez zmian treści nie ma zmienionych wierszy. Zakresy `changed`, `full` i `release` zgłaszają wszystko, więc dawny dług widać w pełnej kontroli."""
from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable

from danaco_git_test.finding import FAIL, OK, AreaResult, Finding

LINE_SCOPED_RULES = ("structure.function-length", "structure.complexity", "comments.", "hollow.")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")
OUTPUT_LIMIT = 40
DIFF_ARGUMENTS = ("-c", "core.quotePath=false", "diff", "--cached", "-M", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=ACMR")


def parse(diff: str) -> dict[str, set[int] | None]:
    """Funkcja zwraca wiersze zmienione w wyniku `git diff -U0`: plik nowy ma wartość None (cały plik), plik przeniesiony bez zmian pusty zbiór."""
    changed: dict[str, set[int] | None] = {}
    path, new = None, False
    for row in diff.splitlines():
        if row.startswith("diff --git "):
            path, new = None, False
        elif row.startswith("new file mode"):
            new = True
        elif row.startswith(("rename to ", "copy to ")):
            path = row.split(" to ", 1)[1]
            changed[path] = set()
        elif row.startswith("+++ "):
            path = row[6:] if row.startswith("+++ b/") else None
            if path is not None:
                changed[path] = None if new else set()
        elif path is not None and changed.get(path) is not None:
            match = HUNK.match(row)
            if match:
                start, count = int(match["start"]), int(match["count"] if match["count"] is not None else 1)
                changed[path].update(range(start, start + count))
    return changed


def staged(git: Callable[..., str]) -> dict[str, set[int] | None]:
    """Funkcja zwraca wiersze zmienione w indeksie względem HEAD (z wykrywaniem przeniesień); `git` wykonuje polecenie git i zwraca standardowe wyjście."""
    return parse(git(*DIFF_ARGUMENTS))


def touches(finding: Finding, changed: dict[str, set[int] | None]) -> bool:
    """Funkcja zwraca prawdę, gdy ustalenie zostaje: reguła spoza reguł funkcji, plik spoza wykazu albo nowy, albo zakres wierszy ustalenia obejmuje zmianę."""
    if not finding.rule.startswith(LINE_SCOPED_RULES) or finding.path not in changed:
        return True
    lines = changed[finding.path]
    if lines is None:
        return True
    return any(number in lines for number in range(finding.line, max(finding.line, finding.end_line) + 1))


def narrow(results: list[AreaResult], changed: dict[str, set[int] | None]) -> list[AreaResult]:
    """Funkcja zwraca wyniki obszarów bez ustaleń reguł funkcji w funkcjach bez zmienionych wierszy; krok niezaliczony tylko przez takie ustalenia staje się zaliczony."""
    narrowed = []
    for result in results:
        kept = [item for item in result.findings if touches(item, changed)]
        if len(kept) == len(result.findings):
            narrowed.append(result)
            continue
        real = [item for item in kept if not item.environment]
        detail = [item.render() for item in real[:OUTPUT_LIMIT]] + ([f"… oraz {len(real) - OUTPUT_LIMIT} kolejnych ustaleń"] if len(real) > OUTPUT_LIMIT else [])
        detail.append(f"pominięto {len(result.findings) - len(kept)} ustaleń w funkcjach bez zmienionych wierszy (zakres staged; pełna kontrola je zgłasza)")
        failing = any(not item.fix_applied for item in real)
        status = FAIL if failing else (OK if result.status == FAIL else result.status)
        narrowed.append(dataclasses.replace(result, status=status, detail=detail, findings=kept))
    return narrowed

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
