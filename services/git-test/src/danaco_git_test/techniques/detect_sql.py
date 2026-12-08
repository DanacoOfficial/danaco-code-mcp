#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect_sql.py
# Responsibility:   Deep detection of defects in SQL and PostgreSQL migrations: locks, unsafe operations, ambiguous and unparsable statements.
# Dependencies:     squawk, sqlfluff (programs of the catalog), services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie błędów w SQL: squawk (blokady i niebezpieczne operacje migracji PostgreSQL, na przykład kolumna NOT NULL bez wartości domyślnej, indeks bez CONCURRENTLY,
usunięcie kolumny) oraz sqlfluff z regułami poprawności (błędy składni, niejednoznaczne kolumny, odwołania, niebezpieczne konstrukcje) bez reguł stylu."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import subprocess

from danaco_git_test.techniques.compat import Finding, ToolFailure, need, read_text, relative, run_tool

ECOSYSTEM = "sql"
SQLFLUFF_RULES = "PRS,AM,CV,RF,ST,AL"
PLACEHOLDER = re.compile(r"\{\{[A-Za-z0-9_.]+\}\}")


def sql_files(root: str, files: list[str] | None) -> list[str]:
    """Funkcja zwraca pliki SQL do kontroli: wskazane albo wszystkie śledzone (bez korpusu błędów)."""
    if files is None:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
        files = [name for name in done.stdout.split("\0") if name]
    return [name for name in files if name.endswith(".sql") and "/corpus/" not in name and os.path.exists(os.path.join(root, name))]

#: Squawk lintuje wyłącznie migracje PostgreSQL; pozostałe skrypty SQL (role, polecenia psql ze zmiennymi, inne dialekty) dają fałszywe błędy składni.
MIGRATION_PATH = re.compile(r"(^|/)(migrations?|migrate|drizzle|alembic|versions)(/|$)")


def static_deep(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje analizę statyczną SQL: squawk dla migracji i sqlfluff z regułami poprawności."""
    targets = sql_files(root, files)
    if not targets:
        return []
    prepared, origin = _prepared(root, targets, workdir)
    migrations = [name for name in prepared if MIGRATION_PATH.search(origin.get(relative(root, name), relative(root, name)))]
    found = (_squawk(root, migrations, config) if migrations else []) + _sqlfluff(root, prepared, config, workdir)
    return [dataclasses.replace(item, path=origin.get(item.path, item.path)) for item in found]


def _prepared(root: str, targets: list[str], workdir: str) -> tuple[list[str], dict[str, str]]:
    """Funkcja zastępuje w kopiach szablonów SQL symbole {{NAZWA}} liczbą 1 (numeracja wierszy bez zmian) i zwraca ścieżki do analizy oraz odwzorowanie na pliki źródłowe."""
    prepared = []
    origin: dict[str, str] = {}
    for name in targets:
        text = read_text(os.path.join(root, name))
        if not PLACEHOLDER.search(text):
            prepared.append(name)
            continue
        copy = os.path.join(workdir, "sql-template-copies", name)
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        with open(copy, "w", encoding="utf-8") as stream:
            stream.write(PLACEHOLDER.sub("1", text))
        prepared.append(copy)
        origin[relative(root, copy)] = name
    return prepared, origin


def _squawk(root: str, targets: list[str], config: dict) -> list[Finding]:
    excluded = [item for name in config.get("squawk_exclude", []) for item in ("--exclude", name)]
    code, output, errors = run_tool([need("squawk"), "--reporter", "json", *excluded, *targets], root, 300)
    start = output.find("[")
    if start < 0:
        if code not in (0, 1):
            raise ToolFailure(f"squawk zakończył się kodem {code}: {errors.strip()[-200:]}")
        return []
    found = []
    for item in json.JSONDecoder().raw_decode(output[start:])[0]:
        found.append(Finding(f"squawk:{item['rule_name']}", relative(root, item["file"]), int(item["line"]) + 1, int(item["column"]) + 1, item["message"], item.get("help") or "", "static-deep", ECOSYSTEM))
    return found


def _sqlfluff(root: str, targets: list[str], config: dict, workdir: str) -> list[Finding]:
    settings = os.path.join(workdir, "sqlfluff.cfg")
    with open(settings, "w", encoding="utf-8") as stream:
        stream.write("[sqlfluff]\nlarge_file_skip_byte_limit = 0\n")
    arguments = [need("sqlfluff"), "lint", "--config", settings, "--dialect", config.get("sql_dialect", "postgres"), "--rules", SQLFLUFF_RULES, "--format", "json", *targets]
    code, output, errors = run_tool(arguments, root, 600)
    start = output.find("[")
    if start < 0:
        if code not in (0, 1):
            raise ToolFailure(f"sqlfluff zakończył się kodem {code}: {errors.strip()[-200:]}")
        return []
    found = []
    for item in json.JSONDecoder().raw_decode(output[start:])[0]:
        for violation in item.get("violations", []):
            found.append(Finding(f"sqlfluff:{violation['code']}", relative(root, item["filepath"]), violation["start_line_no"], violation["start_line_pos"], violation["description"],
                                 f"Reguła {violation['code']} ({violation.get('name', '')}): sqlfluff rules", "static-deep", ECOSYSTEM))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
