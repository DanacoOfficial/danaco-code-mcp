# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/migrations/discover.py
# Responsibility:   Discovers the migrations of the repository (up/down pairs, Flyway, dbmate, Drizzle, plain SQL) with their direction texts and irreversibility marks.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykrywanie migracji SQL repozytorium. Każda migracja ma ścieżkę, tekst kierunku up, opcjonalny tekst kierunku down, znacznik nieodwracalności (`-- irreversible: powód`)
i przesunięcie wierszy, dzięki któremu numer wiersza błędu w pliku tymczasowym wskazuje wiersz oryginału."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from danaco_git_test.techniques.compat import read_text

FLYWAY = re.compile(r"^V(?P<version>\d+(?:[._]\d+)*)__(?P<name>.+)\.sql$")
PLAIN = re.compile(r"^(?P<version>\d+)[_-].+\.sql$")
IRREVERSIBLE = re.compile(r"^\s*--\s*irreversible:\s*(\S.*)$", re.IGNORECASE)
DESTRUCTIVE = re.compile(r"^\s*(DROP\s+(TABLE|COLUMN|SCHEMA|TYPE|VIEW)|TRUNCATE|DELETE\s+FROM|ALTER\s+TABLE\s+\S+\s+DROP\s+COLUMN)\b", re.IGNORECASE)
DBMATE_UP = re.compile(r"^\s*--\s*migrate:up\b", re.IGNORECASE)
DBMATE_DOWN = re.compile(r"^\s*--\s*migrate:down\b", re.IGNORECASE)
REVERSIBLE_KINDS = ("pair", "flyway", "dbmate")
MIGRATION_DIRECTORIES = ("migrations", "migrate", "db/migrations", "sql/migrations")


@dataclass
class Migration:
    """Klasa Migration opisuje jedną migrację: ścieżkę pliku up, teksty obu kierunków, ścieżkę pliku down, znacznik nieodwracalności i przesunięcia wierszy."""

    path: str
    kind: str
    group: str
    order: tuple
    up: str
    up_offset: int = 0
    down: str | None = None
    down_path: str = ""
    down_offset: int = 0
    marker_line: int = 0
    marker_reason: str = ""

    def first_statement_line(self) -> int:
        """Funkcja zwraca numer pierwszego wiersza z instrukcją (bez pustych i komentarzy) w kierunku up pliku."""
        for number, line in enumerate(self.up.splitlines(), 1 + self.up_offset):
            if line.strip() and not line.lstrip().startswith("--"):
                return number
        return 1 + self.up_offset

    def destructive_line(self) -> int:
        """Funkcja zwraca numer wiersza pierwszej instrukcji niszczącej dane w kierunku up (0, gdy takiej nie ma)."""
        for number, line in enumerate(self.up.splitlines(), 1 + self.up_offset):
            if DESTRUCTIVE.match(line):
                return number
        return 0


def _marker(text: str) -> tuple[int, str]:
    for number, line in enumerate(text.splitlines(), 1):
        match = IRREVERSIBLE.match(line)
        if match:
            return number, match.group(1).strip()
    return 0, ""


def _version_key(version: str) -> tuple:
    return tuple(int(part) for part in re.split(r"[._]", version))


def _dbmate(path: str, text: str, group: str) -> Migration | None:
    lines = text.splitlines()
    up_at = next((index for index, line in enumerate(lines) if DBMATE_UP.match(line)), None)
    if up_at is None:
        return None
    down_at = next((index for index, line in enumerate(lines) if DBMATE_DOWN.match(line) and index > up_at), None)
    up_end = down_at if down_at is not None else len(lines)
    up = "\n".join(lines[up_at + 1:up_end])
    down = "\n".join(lines[down_at + 1:]) if down_at is not None else None
    number, reason = _marker(text)
    base = os.path.basename(path)
    return Migration(path, "dbmate", group, (base,), up, up_at + 1, down if down and down.strip() else None, path, (down_at + 1) if down_at is not None else 0, number, reason)


def discover(root: str, files: list[str], config: dict) -> list[Migration]:
    """Funkcja zwraca migracje SQL repozytorium w kolejności wykonania, pogrupowane po katalogu (kolejne grupy są kontrolowane osobno)."""
    names = set(files)
    found: list[Migration] = []
    directories = tuple(config.get("directories") or MIGRATION_DIRECTORIES)
    journals = {os.path.dirname(os.path.dirname(name)) for name in files if name.endswith("meta/_journal.json")}
    for name in sorted(files):
        if not name.endswith(".sql") or name.endswith((".down.sql", ".sql.tpl")):
            continue
        folder, base = os.path.dirname(name), os.path.basename(name)
        in_directory = any(f"/{folder}/".endswith(f"/{item}/") or f"/{folder}/".find(f"/{item}/") >= 0 for item in directories)
        in_journal = folder in journals
        if not (in_directory or in_journal):
            continue
        text = read_text(os.path.join(root, name))
        number, reason = _marker(text)
        up_match = re.match(r"^(?P<stem>.+)\.up\.sql$", base)
        flyway = FLYWAY.match(base)
        if up_match:
            down_path = os.path.join(folder, up_match.group("stem") + ".down.sql")
            down = read_text(os.path.join(root, down_path)) if down_path in names else None
            found.append(Migration(name, "pair", folder, (up_match.group("stem"),), text, 0, down if down and down.strip() else None, down_path if down is not None else "", 0, number, reason))
        elif flyway:
            undo = next((item for item in names if os.path.dirname(item) == folder and re.match(rf"^U{re.escape(flyway.group('version'))}__.+\.sql$", os.path.basename(item))), "")
            down = read_text(os.path.join(root, undo)) if undo else None
            found.append(Migration(name, "flyway", folder, _version_key(flyway.group("version")), text, 0, down, undo, 0, number, reason))
        elif re.match(r"^U\d", base):
            continue
        elif DBMATE_UP.search(text) or any(DBMATE_UP.match(line) for line in text.splitlines()):
            migration = _dbmate(name, text, folder)
            if migration:
                found.append(migration)
        elif in_journal or PLAIN.match(base):
            order: tuple = (base,)
            if in_journal:
                try:
                    tags = [entry["tag"] for entry in json.loads(read_text(os.path.join(root, folder, "meta", "_journal.json"))).get("entries", [])]
                    order = (tags.index(os.path.splitext(base)[0]),) if os.path.splitext(base)[0] in tags else (10 ** 9, base)
                except (ValueError, KeyError, TypeError):
                    order = (base,)
            found.append(Migration(name, "drizzle" if in_journal else "plain", folder, order, text, 0, None, "", 0, number, reason))
    return sorted(found, key=lambda item: (item.group, item.order))


def groups(migrations: list[Migration]) -> dict[str, list[Migration]]:
    """Funkcja grupuje migracje po katalogu z zachowaniem kolejności wykonania."""
    result: dict[str, list[Migration]] = {}
    for item in migrations:
        result.setdefault(item.group, []).append(item)
    return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
