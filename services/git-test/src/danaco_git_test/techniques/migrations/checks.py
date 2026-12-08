# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/migrations/checks.py
# Responsibility:   Rules of the migration check: failing up and down, objects left after down, schema differing after up-down-up, unmarked irreversible migrations, checksum list.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/migrations/cluster.py, services/git-test/src/danaco_git_test/techniques/migrations/discover.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły kontroli migracji. Statyczne: `migrations.irreversible-unmarked` (brak kierunku down bez znacznika `-- irreversible: powód`), `migrations.destructive-unmarked`
(DROP, TRUNCATE, DELETE bez znacznika), `migrations.checksum-mismatch`, `migrations.checksum-unlisted` (poprawiane przez `--fix`), `migrations.checksum-orphan`. Dynamiczne
na tymczasowym PostgreSQL: `migrations.up-failed`, `migrations.down-failed`, `migrations.down-incomplete`, `migrations.roundtrip-schema-differs`."""
from __future__ import annotations

import hashlib
import os
import re

from danaco_git_test.techniques.compat import Finding, read_text

from . import cluster, discover
from .programs import option

CHECKSUM_FILE = ".github/migration-checksums.tsv"
IGNORED_TABLES = ("alembic_version", "schema_migrations", "__drizzle_migrations", "flyway_schema_history")
OBJECT = re.compile(r"^(?:CREATE|ALTER)\s+(?:UNIQUE\s+)?(?:TABLE|INDEX|TYPE|VIEW|MATERIALIZED VIEW|SEQUENCE|FUNCTION|SCHEMA|EXTENSION|DOMAIN)\s+(?:ONLY\s+|IF NOT EXISTS\s+)?(?P<name>[\w.\"]+)", re.IGNORECASE)


def normalize(dump: str, ignored: tuple[str, ...]) -> list[str]:
    """Funkcja rozbija zrzut schematu na instrukcje (bez komentarzy, SET i poleceń psql) i pomija obiekty tabel pomocniczych narzędzi migracji."""
    statements: list[str] = []
    buffer: list[str] = []
    for line in dump.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("--", "\\", "SET ")) or stripped.startswith("SELECT pg_catalog.set_config"):
            continue
        buffer.append(stripped)
        if stripped.endswith(";"):
            statements.append(" ".join(buffer))
            buffer = []
    return [item for item in statements if not any(re.search(rf"\b{re.escape(name)}\b", item) for name in ignored)]


def object_name(statement: str) -> str:
    """Funkcja zwraca nazwę obiektu z instrukcji CREATE albo ALTER (bez schematu public i cudzysłowów); pusty napis, gdy instrukcja nie nazywa obiektu."""
    match = OBJECT.match(statement)
    return match.group("name").replace('"', "").removeprefix("public.") if match else ""


def owner(name: str, migrations: list[discover.Migration]) -> discover.Migration:
    """Funkcja zwraca migrację, której kierunek up wspomina obiekt (ostatnią pasującą); bez dopasowania ostatnią migrację grupy."""
    short = name.split(".")[-1]
    matching = [item for item in migrations if short and re.search(rf"\b{re.escape(short)}\b", item.up, re.IGNORECASE)]
    return (matching or migrations)[-1 if not matching else 0]


def static_findings(migrations: list[discover.Migration], config: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia statyczne: migracje nieodwracalne i niszczące dane bez znacznika `-- irreversible: powód`."""
    found: list[Finding] = []
    require_down = bool(option(config, "require_down", True))
    for item in migrations:
        destructive = item.destructive_line()
        if item.down is None and require_down and not item.marker_line and item.kind in discover.REVERSIBLE_KINDS:
            line = destructive or item.first_statement_line()
            found.append(Finding("migrations.irreversible-unmarked", item.path, line, 1, "migracja nie ma kierunku down i nie jest oznaczona jako nieodwracalna; cofnięcie wdrożenia nie jest możliwe.",
                                 "dodaj plik albo sekcję down albo wiersz `-- irreversible: powód` w migracji", "migrations", "sql"))
        elif destructive and not item.marker_line:
            found.append(Finding("migrations.destructive-unmarked", item.path, destructive, 1, "migracja usuwa dane lub strukturę (DROP, TRUNCATE, DELETE), a kierunek down nie przywróci danych; nie jest oznaczona jako nieodwracalna.",
                                 "dodaj wiersz `-- irreversible: powód` albo zachowaj dane (kopia tabeli) przed usunięciem", "migrations", "sql"))
    return found


def digest(root: str, path: str) -> str:
    """Funkcja zwraca sumę SHA-256 pliku."""
    with open(os.path.join(root, path), "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def checksum_findings(root: str, files: list[str], migrations: list[discover.Migration], config: dict) -> list[Finding]:
    """Funkcja porównuje sumy plików migracji z wykazem sum (`.github/migration-checksums.tsv`: suma, tabulator, ścieżka); z opcją fix dopisuje brakujące wpisy."""
    listing = str(option(config, "checksums", CHECKSUM_FILE))
    if listing not in files and not os.path.exists(os.path.join(root, listing)):
        return []
    listed: dict[str, tuple[str, int]] = {}
    for number, line in enumerate(read_text(os.path.join(root, listing)).splitlines(), 1):
        if line.strip() and not line.startswith("#") and "\t" in line:
            value, path = line.split("\t", 1)
            listed[path.strip()] = (value.strip(), number)
    found: list[Finding] = []
    wanted = sorted({path for item in migrations for path in (item.path, item.down_path) if path and path in files})
    additions: list[str] = []
    for path in wanted:
        actual = digest(root, path)
        if path not in listed:
            additions.append(f"{actual}\t{path}")
            found.append(Finding("migrations.checksum-unlisted", path, 1, 1, f"plik migracji nie ma sumy w {listing}.", f"dopisz wiersz `{actual}\\t{path}` (opcja --fix)", "migrations", "sql"))
        elif listed[path][0] != actual:
            found.append(Finding("migrations.checksum-mismatch", path, 1, 1, f"suma pliku migracji {actual[:12]} różni się od sumy zapisanej w {listing} ({listed[path][0][:12]}); zastosowana migracja nie może się zmienić.",
                                 "przywróć treść zastosowanej migracji, a zmianę wprowadź nową migracją", "migrations", "sql"))
    for path, (_, number) in sorted(listed.items(), key=lambda pair: pair[1][1]):
        if path not in files and not os.path.exists(os.path.join(root, path)):
            found.append(Finding("migrations.checksum-orphan", listing, number, 1, f"wykaz sum wymienia plik {path}, którego nie ma w repozytorium; migracja zniknęła po zastosowaniu.", "przywróć plik migracji", "migrations", "sql"))
    if additions and config.get("fix"):
        with open(os.path.join(root, listing), "a", encoding="utf-8") as stream:
            stream.write("".join(line + "\n" for line in additions))
        added = {line.split("\t", 1)[1] for line in additions}
        found = [Finding(**{**item.to_dict(), "stack": (), "fix_applied": True}) if item.rule == "migrations.checksum-unlisted" and item.path in added else item for item in found]
    return found


def _materialize(item: discover.Migration, direction: str, workdir: str, index: int) -> tuple[str, str, int]:
    """Funkcja zapisuje kierunek migracji do pliku tymczasowego z pustymi wierszami na początku (numer wiersza błędu odpowiada oryginałowi); zwraca ścieżkę, ścieżkę oryginału i przesunięcie."""
    text, offset, source = (item.up, item.up_offset, item.path) if direction == "up" else (item.down or "", item.down_offset, item.down_path or item.path)
    target = os.path.join(workdir, f"{index:04d}-{direction}.sql")
    with open(target, "w", encoding="utf-8") as stream:
        stream.write("\n" * offset + text + "\n")
    return target, source, offset


def _run_direction(server: cluster.Cluster, items: list[discover.Migration], direction: str, workdir: str, rule: str, message: str) -> Finding | None:
    for index, item in enumerate(items):
        target, source, _ = _materialize(item, direction, workdir, index)
        ok, line, text = server.run_file(target, workdir)
        if not ok:
            return Finding(rule, source, line, 1, f"{message}: {text}", "popraw instrukcję w wierszu; migracja musi wykonać się na pustej bazie PostgreSQL w kolejności plików", "migrations", "sql")
    return None


def dynamic_findings(server: cluster.Cluster, items: list[discover.Migration], config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje migracje jednej grupy na pustej bazie: up, down (odwrotnie) i ponownie up, porównując schemat po każdym etapie."""
    ignored = tuple(option(config, "ignore_tables", IGNORED_TABLES))
    server.reset(workdir)
    baseline = set(normalize(server.dump(workdir), ignored))
    failure = _run_direction(server, items, "up", workdir, "migrations.up-failed", "migracja nie wykonuje się na PostgreSQL")
    if failure:
        return [failure]
    first = normalize(server.dump(workdir), ignored)
    if any(item.down is None for item in items):
        return []
    reverse = list(reversed(items))
    for index, item in enumerate(reverse):
        target, source, _ = _materialize(item, "down", workdir, index)
        ok, line, text = server.run_file(target, workdir)
        if not ok:
            return [Finding("migrations.down-failed", source, line, 1, f"kierunek down nie wykonuje się po up: {text}", "popraw kierunek down tak, aby cofał dokładnie to, co robi up", "migrations", "sql")]
    found: list[Finding] = []
    left = [item for item in normalize(server.dump(workdir), ignored) if item not in baseline]
    for statement in left:
        name = object_name(statement)
        if name:
            migration = owner(name, items)
            found.append(Finding("migrations.down-incomplete", migration.down_path or migration.path, max(1, migration.down_offset + 1), 1,
                                 f"po down obiekt {name} nadal istnieje w schemacie; down nie cofa up.", f"dodaj do kierunku down usunięcie obiektu {name}", "migrations", "sql"))
    if left:
        server.reset(workdir)
    failure = _run_direction(server, items, "up", workdir, "migrations.up-failed", "ponowne up po down nie wykonuje się")
    if failure:
        return found + [failure]
    third = normalize(server.dump(workdir), ignored)
    for statement in sorted(set(first) ^ set(third)):
        name = object_name(statement)
        migration = owner(name, items) if name else items[0]
        found.append(Finding("migrations.roundtrip-schema-differs", migration.path, migration.first_statement_line(), 1,
                             f"schemat po up, down i ponownym up różni się od schematu po pierwszym up: {statement[:120]}", "down musi przywracać stan sprzed up; popraw kierunek down", "migrations", "sql"))
        break
    return found


def analyze(root: str, files: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca ustalenia kontroli migracji repozytorium; bez migracji zwraca pustą listę. Brak programów PostgreSQL zgłasza ToolMissing."""
    migrations = discover.discover(root, files, config)
    if not migrations:
        return []
    found = static_findings(migrations, config) + checksum_findings(root, files, migrations, config)
    if option(config, "database", True):
        with cluster.Cluster(config) as server:
            for items in discover.groups(migrations).values():
                found += dynamic_findings(server, items, config, workdir)
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
