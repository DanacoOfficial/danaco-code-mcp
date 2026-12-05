#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/sql_rules.py
# Responsibility:   Own rules of the SQL suite: migrations without a transaction and UPDATE or DELETE without WHERE above sqlfluff.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu SQL ponad sqlfluff: `sql.migration-without-transaction` (migracja zmieniająca schemat albo dane bez `BEGIN` i `COMMIT`; wyjątek: plik z
`CONCURRENTLY` albo komentarzem `-- no-transaction`) i `sql.update-without-where` (`UPDATE` albo `DELETE` bez `WHERE`, który zmienia wszystkie wiersze tabeli). Reguły podają
plik, wiersz i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "sql"
TECHNIQUE = "sql-rules"
MIGRATION_PATH = re.compile(r"(?:^|/)(?:migrations?|migrate)/|(?:^|/)V\d+__|(?:^|/)\d+[_-][^/]*\.sql$", re.IGNORECASE)
CHANGING = re.compile(r"^\s*(?:CREATE|ALTER|DROP|UPDATE|INSERT|DELETE|TRUNCATE)\b", re.IGNORECASE)
BEGIN = re.compile(r"^\s*(?:BEGIN|START\s+TRANSACTION)\b", re.IGNORECASE)
COMMIT = re.compile(r"^\s*COMMIT\b", re.IGNORECASE)
DESTRUCTIVE = re.compile(r"^\s*(?:UPDATE|DELETE\s+FROM)\b", re.IGNORECASE)
WHERE = re.compile(r"\bWHERE\b", re.IGNORECASE)
NO_TRANSACTION = re.compile(r"--\s*no-transaction", re.IGNORECASE)
TOKENS = re.compile(r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'|\"[^\"]*\"|;|\n|[^;\n'\"/-]+|.", re.DOTALL)


def statements(text: str) -> list[tuple[int, str]]:
    """Funkcja zwraca instrukcje pliku jako pary (numer wiersza pierwszego znaku instrukcji, tekst bez komentarzy), z napisami zastąpionymi pustymi."""
    result: list[tuple[int, str]] = []
    line, start, buffer = 1, 0, []
    for match in TOKENS.finditer(text):
        token = match.group(0)
        if token.startswith("--") or token.startswith("/*"):
            line += token.count("\n")
            continue
        if token == ";":
            body = "".join(buffer).strip()
            if body:
                result.append((start, body))
            buffer, start = [], 0
            continue
        if token == "\n":
            line += 1
            buffer.append(" ")
            continue
        if token[0] in "'\"":
            token = "''"
        if not start and token.strip():
            start = line
        buffer.append(token)
    body = "".join(buffer).strip()
    if body:
        result.append((start, body))
    return result


def migration_without_transaction(path: str, text: str, parsed: list[tuple[int, str]]) -> list[Finding]:
    """Funkcja zwraca brak transakcji w migracji: pierwszą instrukcję zmieniającą, gdy plik migracji nie ma `BEGIN` i `COMMIT`."""
    if not MIGRATION_PATH.search(path) or "CONCURRENTLY" in text.upper() or NO_TRANSACTION.search(text):
        return []
    if any(BEGIN.match(body) for _, body in parsed) and any(COMMIT.match(body) for _, body in parsed):
        return []
    for line, body in parsed:
        if CHANGING.match(body):
            return [Finding("sql.migration-without-transaction", path, line, 1, "migracja zmienia schemat albo dane poza transakcją: awaria w połowie pliku zostawi bazę w stanie pośrednim, którego nie da się powtórzyć.",
                            "Otocz instrukcje parą `BEGIN;` i `COMMIT;` albo dodaj komentarz `-- no-transaction` z uzasadnieniem.", TECHNIQUE, ECOSYSTEM)]
    return []


def update_without_where(path: str, parsed: list[tuple[int, str]]) -> list[Finding]:
    """Funkcja zwraca instrukcje `UPDATE` i `DELETE FROM` bez `WHERE`."""
    return [Finding("sql.update-without-where", path, line, 1, "instrukcja zmienia albo usuwa wszystkie wiersze tabeli, bo nie ma warunku `WHERE`.",
                    "Dodaj `WHERE` ograniczający wiersze albo użyj jawnie `TRUNCATE`, jeżeli intencją jest opróżnienie tabeli.", TECHNIQUE, ECOSYSTEM)
            for line, body in parsed if DESTRUCTIVE.match(body) and not WHERE.search(body)]


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku SQL."""
    parsed = statements(text)
    return sorted(migration_without_transaction(path, text, parsed) + update_without_where(path, parsed), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
