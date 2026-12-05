#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/shell_rules.py
# Responsibility:   Own rules of the Shell suite: strict mode of the script and quoting of variables above shellcheck.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu Shell ponad shellcheck: `sh.missing-strict-mode` (skrypt bez `set -e` i `set -u`, a dla bash także bez `pipefail`) oraz `sh.unquoted-variable`
(rozwinięcie zmiennej poza cudzysłowem w argumencie polecenia albo w teście `[ ]`, podatne na dzielenie słów i rozwijanie nazw plików). Reguły podają plik, wiersz,
kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "shell"
TECHNIQUE = "shell-rules"
SINGLE_QUOTED = re.compile(r"'[^']*'")
DOUBLE_QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"")
COMMENT = re.compile(r"(?:^|\s)#.*$")
VARIABLE = re.compile(r"\$(?:\{[A-Za-z_]\w*[^}]*\}|[A-Za-z_]\w*|[0-9])")
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?")
SKIPPED_LINE = re.compile(r"^\s*(?:(?:export|local|readonly|declare|typeset)\s+)?[A-Za-z_]\w*\+?=|^\s*(?:\[\[|\(\(|case\b|for\b|select\b|\}|fi\b|done\b|esac\b)|^\s*$")
SET_LINE = re.compile(r"^\s*set\s+(.+?)\s*(?:;.*)?$")
SHEBANG = re.compile(r"^#!\s*(?:/usr/bin/env\s+)?(\S+)(?:\s+(\S+))?")


def interpreter(lines: list[str]) -> str:
    """Funkcja zwraca nazwę interpretera ze wiersza shebang (`bash`, `sh`, `dash`...) albo `bash`, gdy skrypt nie ma shebangu."""
    match = SHEBANG.match(lines[0]) if lines else None
    if not match:
        return "bash"
    first = match.group(1).rsplit("/", 1)[-1]
    return (match.group(2) or first).rsplit("/", 1)[-1] if first == "env" else first


def strict_flags(lines: list[str]) -> tuple[bool, bool, bool]:
    """Funkcja zwraca (errexit, nounset, pipefail) ustawione przez `set` w pierwszych trzydziestu wierszach skryptu."""
    errexit = nounset = pipefail = False
    for line in lines[:30]:
        match = SET_LINE.match(line)
        if not match:
            continue
        tokens = match.group(1).split()
        for position, token in enumerate(tokens):
            if token.startswith("-") and not token.startswith("--"):
                errexit = errexit or "e" in token
                nounset = nounset or "u" in token
            if token.startswith("-") and not token.startswith("--") and token.endswith("o") and position + 1 < len(tokens):
                option = tokens[position + 1]
                errexit = errexit or option == "errexit"
                nounset = nounset or option == "nounset"
                pipefail = pipefail or option == "pipefail"
    return errexit, nounset, pipefail


def missing_strict_mode(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca brak trybu ścisłego: `set -e` i `set -u` w każdym skrypcie oraz `pipefail` w skryptach bash."""
    shell = interpreter(lines)
    errexit, nounset, pipefail = strict_flags(lines)
    missing = [name for name, present in (("-e", errexit), ("-u", nounset), ("-o pipefail", pipefail or shell in ("sh", "dash", "ash"))) if not present]
    if not missing:
        return []
    return [Finding("sh.missing-strict-mode", path, 1, 1, f"skrypt nie ustawia trybu ścisłego (brak: {', '.join(missing)}): nieudane polecenie, niezdefiniowana zmienna albo błąd w potoku nie przerwie skryptu.",
                    "Dodaj na początku skryptu `set -euo pipefail` (w `sh` bez pipefail: `set -eu`).", TECHNIQUE, ECOSYSTEM)]


def code_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Funkcja zwraca pary (numer wiersza, wiersz kodu) bez komentarzy, treści here-document i zawartości napisów."""
    result = []
    terminator = ""
    for number, line in enumerate(lines, 1):
        if terminator:
            if line.strip() == terminator:
                terminator = ""
            continue
        opened = HEREDOC.search(line)
        if opened:
            terminator = opened.group(1)
        text = COMMENT.sub("", DOUBLE_QUOTED.sub('""', SINGLE_QUOTED.sub("''", line)))
        result.append((number, text))
    return result


def unquoted_variables(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca rozwinięcia zmiennych poza cudzysłowem w poleceniach; pomijane są przypisania, `[[ ]]`, `(( ))`, `case`, `for` i napisy w cudzysłowach."""
    found = []
    for number, text in code_lines(lines):
        if SKIPPED_LINE.match(text):
            continue
        match = VARIABLE.search(re.sub(r"\$\(\(.*?\)\)", "", text))
        if match:
            found.append(Finding("sh.unquoted-variable", path, number, text.find(match.group(0)) + 1, f"rozwinięcie `{match.group(0)}` poza cudzysłowem: wartość z odstępami albo znakami `*` i `?` zostanie podzielona i rozwinięta na wiele argumentów.",
                                 f"Użyj `\"{match.group(0)}\"` (w cudzysłowie).", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu skryptu powłoki."""
    lines = text.split("\n")
    return sorted(missing_strict_mode(path, lines) + unquoted_variables(path, lines), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
