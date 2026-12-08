#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/rules_source.py
# Responsibility:   Source scanning helpers of the code rules: masking of comments and strings and extraction of functions with length and complexity.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia odczytu kodu dla reguł: maskowanie komentarzy i literałów tekstowych z zachowaniem układu wierszy oraz wydzielanie funkcji z długością, miejscem
w pliku i złożonością cyklomatyczną. Python jest czytany drzewem składni, TypeScript, JavaScript, Go i Rust dopasowaniem nagłówków funkcji i nawiasów klamrowych
na tekście bez komentarzy i literałów (przybliżenie: złożoność liczy słowa kluczowe rozgałęzień i operatory logiczne ciała funkcji łącznie z funkcjami zagnieżdżonymi)."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass

LANGUAGES = {".py": "python", ".ts": "script", ".tsx": "script", ".js": "script", ".jsx": "script", ".mjs": "script", ".cjs": "script", ".mts": "script", ".cts": "script", ".go": "go", ".rs": "rust"}
COMMENTS = {"python": r"#[^\n]*", "script": r"//[^\n]*|/\*.*?\*/", "go": r"//[^\n]*|/\*.*?\*/", "rust": r"//[^\n]*|/\*.*?\*/"}
STRINGS = {
    "python": r'"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'',
    "script": r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`',
    "go": r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|`[^`]*`',
    "rust": r'r#*"[^"]*"#*|"(?:\\.|[^"\\])*"|\'(?:\\.[^\']*|[^\'\\\n])\'',
}
MASKS = {name: re.compile(f"(?P<c>{COMMENTS[name]})|(?P<s>{STRINGS[name]})", re.DOTALL) for name in COMMENTS}
FUNCTION_PATTERNS = {
    "script": (
        re.compile(r"\bfunction\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*(?:<[^>(]*>)?\([^)]*\)[^{;]*\{"),
        re.compile(r"\b(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=>\s*\{"),
        re.compile(r"^[ \t]*(?:(?:public|private|protected|static|readonly|async|get|set|override)\s+)*(?P<name>[A-Za-z_$][\w$]*)\s*(?:<[^>(]*>)?\([^)]*\)\s*(?::\s*[^{;=]+)?\{", re.MULTILINE),
    ),
    "go": (re.compile(r"\bfunc\s*(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\([^)]*\)[^{;]*\{"),),
    "rust": (re.compile(r"\bfn\s+(?P<name>[A-Za-z_]\w*)\s*(?:<[^>]*>)?\([^)]*\)[^{;]*\{"),),
}
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "else", "function", "constructor_call", "with", "super"}
BRANCHES = {
    "script": re.compile(r"\bif\b|\bfor\b|\bwhile\b|\bcase\b|\bcatch\b|&&|\|\||\?\?|\?(?![.?])"),
    "go": re.compile(r"\bif\b|\bfor\b|\bcase\b|&&|\|\|"),
    "rust": re.compile(r"\bif\b|\bwhile\b|\bfor\b|\bloop\b|=>|&&|\|\|"),
}


@dataclass(frozen=True)
class Unit:
    """Klasa Unit opisuje funkcję albo metodę: nazwę, położenie początku, długość w wierszach i złożoność cyklomatyczną."""

    name: str
    line: int
    column: int
    end_line: int
    complexity: int

    @property
    def lines(self) -> int:
        """Zwraca liczbę wierszy funkcji od nagłówka do zamknięcia."""
        return self.end_line - self.line + 1


def language_of(path: str) -> str | None:
    """Zwraca język pliku po rozszerzeniu albo None dla pliku spoza obsługiwanych języków."""
    for extension, language in LANGUAGES.items():
        if path.endswith(extension):
            return language
    return None


def mask(text: str, language: str) -> str:
    """Zastępuje komentarze i literały tekstowe spacjami, zachowując podziały wierszy i długość tekstu."""
    pattern = MASKS[language]
    return pattern.sub(lambda found: re.sub(r"[^\n]", " ", found.group(0)), text)


def position(text: str, offset: int) -> tuple[int, int]:
    """Zwraca wiersz i kolumnę (od 1) przesunięcia w tekście."""
    line = text.count("\n", 0, offset) + 1
    return line, offset - (text.rfind("\n", 0, offset) + 1) + 1


def closing_brace(masked: str, opening: int) -> int:
    """Zwraca przesunięcie klamry zamykającej dla klamry otwierającej albo -1, gdy nawiasy są niezrównoważone."""
    depth = 0
    for index in range(opening, len(masked)):
        character = masked[index]
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def python_units(text: str) -> list[Unit]:
    """Zwraca funkcje i metody Pythona z długością i złożonością z drzewa składni (funkcje zagnieżdżone liczone osobno)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    units = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            first = min([node.lineno] + [item.lineno for item in node.decorator_list])
            units.append(Unit(node.name, first, node.col_offset + 1, node.end_lineno or node.lineno, 1 + _python_branches(node)))
    return sorted(units, key=lambda unit: unit.line)


def _python_branches(function: ast.AST) -> int:
    """Zlicza rozgałęzienia ciała funkcji Pythona bez ciał funkcji zagnieżdżonych."""
    total = 0
    pending = list(ast.iter_child_nodes(function))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Assert)):
            total += 1
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            total += 1 + len(node.ifs)
        elif isinstance(node, ast.match_case):
            total += 1
        pending.extend(ast.iter_child_nodes(node))
    return total


def brace_units(text: str, language: str) -> list[Unit]:
    """Zwraca funkcje TypeScript, JavaScript, Go i Rust z długością i przybliżoną złożonością."""
    masked = mask(text, language)
    units: dict[int, Unit] = {}
    for pattern in FUNCTION_PATTERNS[language]:
        for found in pattern.finditer(masked):
            name = found.group("name")
            if name in KEYWORDS:
                continue
            opening = found.end() - 1
            closing = closing_brace(masked, opening)
            if closing < 0:
                continue
            start = found.start("name") if found.group(0).lstrip().startswith(name) else found.start()
            line, column = position(masked, start)
            end_line, _ = position(masked, closing)
            body = masked[opening:closing]
            units.setdefault(opening, Unit(name, line, column, end_line, 1 + len(BRANCHES[language].findall(body))))
    return sorted(units.values(), key=lambda unit: (unit.line, unit.column))


def units_of(path: str, text: str) -> list[Unit]:
    """Zwraca funkcje pliku według jego języka; plik spoza obsługiwanych języków nie ma funkcji."""
    language = language_of(path)
    if language is None:
        return []
    return python_units(text) if language == "python" else brace_units(text, language)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
