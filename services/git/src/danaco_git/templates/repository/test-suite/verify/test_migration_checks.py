# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           test-suite/verify/test_migration_checks.py
# Responsibility:   Corpus of the migration rules: at least five injected defects found at the exact place and three correct migrations not reported, per rule.
# Dependencies:     tools/verify/migrations/checks.py, tools/verify/migrations/discover.py, PostgreSQL programs from the program provider
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł kontroli migracji. Przypadki `bug` muszą dać ustalenie reguły w podanym pliku i wierszu, przypadki `ok` nie mogą dać żadnego ustalenia tej reguły (przypadki
dynamiczne: żadnego ustalenia migracji). Przypadki dynamiczne wykonują migracje na tymczasowym PostgreSQL; brak programów PostgreSQL daje pominięcie z napisem „niesprawdzone”."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "verify"))
from findings import ToolMissing  # noqa: E402
from migrations import checks, discover  # noqa: E402

STATIC = {"database": False}
LISTING = ".github/migration-checksums.tsv"


def pair(number, name, up, down=None):
    """Funkcja zwraca pliki pary up/down o numerze i nazwie; bez down tylko plik up."""
    files = {f"migrations/{number:03d}_{name}.up.sql": up}
    if down is not None:
        files[f"migrations/{number:03d}_{name}.down.sql"] = down
    return files


def merge(*parts):
    """Funkcja łączy słowniki plików."""
    result = {}
    for part in parts:
        result.update(part)
    return result


def sums(files, skip=()):
    """Funkcja zwraca treść wykazu sum dla plików migracji (bez pominiętych)."""
    rows = [f"{hashlib.sha256((text if text.endswith(chr(10)) else text + chr(10)).encode()).hexdigest()}\t{path}" for path, text in sorted(files.items()) if path.endswith(".sql") and path not in skip]
    return "\n".join(rows) + "\n"


T1_UP, T1_DOWN = "CREATE TABLE a (id integer PRIMARY KEY);", "DROP TABLE a;"
BASE = pair(1, "a", T1_UP, T1_DOWN)

# Krotka zawiera (nazwa, pliki, reguła, ścieżka, wiersz), a lista obejmuje przypadki błędów statycznych.
STATIC_BUGS = [
    ("irreversible-pair-up-only", pair(1, "a", T1_UP), "migrations.irreversible-unmarked", "migrations/001_a.up.sql", 1),
    ("irreversible-pair-column", merge(BASE, pair(2, "b", "-- kolumna\nALTER TABLE a ADD COLUMN c integer;")), "migrations.irreversible-unmarked", "migrations/002_b.up.sql", 2),
    ("irreversible-flyway", {"migrations/V1__init.sql": "CREATE TABLE a (id integer);"}, "migrations.irreversible-unmarked", "migrations/V1__init.sql", 1),
    ("irreversible-dbmate", {"migrations/20260101_init.sql": "-- migrate:up\nCREATE TABLE a (id integer);\n"}, "migrations.irreversible-unmarked", "migrations/20260101_init.sql", 2),
    ("irreversible-pair-index", merge(BASE, pair(2, "i", "-- indeks\nCREATE INDEX i ON a (id);")), "migrations.irreversible-unmarked", "migrations/002_i.up.sql", 2),
    ("destructive-drop-table", pair(1, "d", "-- usuniecie\nDROP TABLE a;", "CREATE TABLE a (id integer);"), "migrations.destructive-unmarked", "migrations/001_d.up.sql", 2),
    ("destructive-truncate", pair(1, "d", "TRUNCATE a;", "SELECT 1;"), "migrations.destructive-unmarked", "migrations/001_d.up.sql", 1),
    ("destructive-delete", pair(1, "d", "-- czyszczenie\n-- tabeli\nDELETE FROM a;", "SELECT 1;"), "migrations.destructive-unmarked", "migrations/001_d.up.sql", 3),
    ("destructive-drop-column", pair(1, "d", "ALTER TABLE a DROP COLUMN c;", "ALTER TABLE a ADD COLUMN c integer;"), "migrations.destructive-unmarked", "migrations/001_d.up.sql", 1),
    ("destructive-drizzle-drop-type", {"migrations/0001_x.sql": "-- usuniecie\nDROP TYPE mood;"}, "migrations.destructive-unmarked", "migrations/0001_x.sql", 2),
]
STATIC_OK = [
    ("marker-pair-up-only", pair(1, "a", "-- irreversible: dane źródłowe zostają w archiwum\n" + T1_UP), "migrations.irreversible-unmarked"),
    ("pair-with-down", BASE, "migrations.irreversible-unmarked"),
    ("drizzle-without-down-nondestructive", {"migrations/0001_x.sql": "CREATE TABLE a (id integer);"}, "migrations.irreversible-unmarked"),
    ("marker-destructive", pair(1, "d", "-- irreversible: tabela zastąpiona widokiem\nDROP TABLE a;", "SELECT 1;"), "migrations.destructive-unmarked"),
    ("nondestructive-pair", merge(BASE, pair(2, "b", "ALTER TABLE a ADD COLUMN c integer;", "ALTER TABLE a DROP COLUMN c;")), "migrations.destructive-unmarked"),
    ("drop-in-comment-only", pair(1, "d", "-- DROP TABLE a;\nSELECT 1;", "SELECT 1;"), "migrations.destructive-unmarked"),
]

# Lista dotyczy błędów dynamicznych, a krotka zawiera (nazwa, pliki, reguła, ścieżka, wiersz).
DYNAMIC_BUGS = [
    ("up-syntax", pair(1, "a", "CREATE TABEL a (id integer);", "SELECT 1;"), "migrations.up-failed", "migrations/001_a.up.sql", 1),
    ("up-missing-table", merge(BASE, pair(2, "b", "-- widok\nINSERT INTO missing VALUES (1);", "SELECT 1;")), "migrations.up-failed", "migrations/002_b.up.sql", 2),
    ("up-duplicate-table", merge(BASE, pair(2, "b", "CREATE TABLE a (id integer);", "SELECT 1;")), "migrations.up-failed", "migrations/002_b.up.sql", 1),
    ("up-unknown-type", pair(1, "a", "CREATE TABLE a (id nosuchtype);", "SELECT 1;"), "migrations.up-failed", "migrations/001_a.up.sql", 1),
    ("up-foreign-key-missing", pair(1, "a", "CREATE TABLE a (id integer REFERENCES nowhere (id));", "SELECT 1;"), "migrations.up-failed", "migrations/001_a.up.sql", 1),
    ("down-missing-table", pair(1, "a", T1_UP, "DROP TABLE nothere;"), "migrations.down-failed", "migrations/001_a.down.sql", 1),
    ("down-syntax", pair(1, "a", T1_UP, "DROP TABEL a;"), "migrations.down-failed", "migrations/001_a.down.sql", 1),
    ("down-type-in-use", pair(1, "a", "CREATE TYPE mood AS ENUM ('a');\nCREATE TABLE a (m mood);", "DROP TYPE mood;\nDROP TABLE a;"), "migrations.down-failed", "migrations/001_a.down.sql", 1),
    ("down-parent-before-child", merge(pair(1, "a", T1_UP, "DROP TABLE a;"), pair(2, "b", "CREATE TABLE b (a_id integer REFERENCES a (id));", "SELECT 1;")), "migrations.down-failed", "migrations/001_a.down.sql", 1),
    ("down-wrong-column", merge(BASE, pair(2, "b", "ALTER TABLE a ADD COLUMN c integer;", "ALTER TABLE a DROP COLUMN d;")), "migrations.down-failed", "migrations/002_b.down.sql", 1),
    ("incomplete-table", pair(1, "a", T1_UP, "SELECT 1;"), "migrations.down-incomplete", "migrations/001_a.down.sql", 1),
    ("incomplete-type", pair(1, "a", "CREATE TYPE mood AS ENUM ('a');", "SELECT 1;"), "migrations.down-incomplete", "migrations/001_a.down.sql", 1),
    ("incomplete-sequence", pair(1, "a", "CREATE SEQUENCE seq_a;", "SELECT 1;"), "migrations.down-incomplete", "migrations/001_a.down.sql", 1),
    ("incomplete-view", pair(1, "a", "CREATE VIEW v_a AS SELECT 1 AS x;", "SELECT 1;"), "migrations.down-incomplete", "migrations/001_a.down.sql", 1),
    ("incomplete-second-table", merge(BASE, pair(2, "b", "CREATE TABLE b (id integer);", "SELECT 1;")), "migrations.down-incomplete", "migrations/002_b.down.sql", 1),
    ("roundtrip-role", merge(pair(1, "a", "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verify_marker') THEN CREATE ROLE verify_marker; CREATE TABLE first_run (id integer); END IF; END $$;",
                                  "DROP TABLE IF EXISTS first_run;")), "migrations.roundtrip-schema-differs", "migrations/001_a.up.sql", 1),
    ("roundtrip-role-index", merge(pair(1, "a", T1_UP + "\nDO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verify_marker') THEN CREATE ROLE verify_marker; CREATE INDEX first_run ON a (id); END IF; END $$;",
                                       "DROP TABLE a;")), "migrations.roundtrip-schema-differs", "migrations/001_a.up.sql", 1),
    ("roundtrip-role-column", merge(pair(1, "a", T1_UP + "\nDO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verify_marker') THEN CREATE ROLE verify_marker; ALTER TABLE a ADD COLUMN first_run integer; END IF; END $$;",
                                       "DROP TABLE a;")), "migrations.roundtrip-schema-differs", "migrations/001_a.up.sql", 1),
    ("roundtrip-database-setting", merge(pair(1, "a", "DO $$ BEGIN IF current_setting('verify.seen', true) IS NULL THEN EXECUTE 'ALTER DATABASE postgres SET verify.seen = 1'; CREATE TABLE first_run (id integer); END IF; END $$;",
                                              "DROP TABLE IF EXISTS first_run;")), "migrations.roundtrip-schema-differs", "migrations/001_a.up.sql", 1),
    ("roundtrip-database-comment", merge(pair(1, "a", "DO $$ BEGIN IF shobj_description((SELECT oid FROM pg_database WHERE datname = 'postgres'), 'pg_database') IS DISTINCT FROM 'x' THEN COMMENT ON DATABASE postgres IS 'x'; CREATE TABLE first_run (id integer); END IF; END $$;",
                                                 "DROP TABLE IF EXISTS first_run;")), "migrations.roundtrip-schema-differs", "migrations/001_a.up.sql", 1),
]
DYNAMIC_OK = [
    ("single-pair", BASE),
    ("parent-and-child", merge(BASE, pair(2, "b", "CREATE TABLE b (a_id integer REFERENCES a (id));", "DROP TABLE b;"))),
    ("index-and-column", merge(BASE, pair(2, "b", "ALTER TABLE a ADD COLUMN c integer;\nCREATE INDEX a_c ON a (c);", "DROP INDEX a_c;\nALTER TABLE a DROP COLUMN c;"))),
    ("type-and-table", pair(1, "a", "CREATE TYPE mood AS ENUM ('a');\nCREATE TABLE a (m mood);", "DROP TABLE a;\nDROP TYPE mood;")),
    ("flyway-with-undo", {"migrations/V1__init.sql": T1_UP, "migrations/U1__init.sql": T1_DOWN}),
]

CS_BUGS = [
    ("mismatch-up", "migrations.checksum-mismatch", "migrations/001_a.up.sql", 1),
    ("mismatch-down", "migrations.checksum-mismatch", "migrations/001_a.down.sql", 1),
    ("mismatch-second", "migrations.checksum-mismatch", "migrations/002_b.up.sql", 1),
    ("unlisted-up", "migrations.checksum-unlisted", "migrations/002_b.up.sql", 1),
    ("unlisted-down", "migrations.checksum-unlisted", "migrations/002_b.down.sql", 1),
    ("unlisted-first", "migrations.checksum-unlisted", "migrations/001_a.up.sql", 1),
    ("orphan-first-row", "migrations.checksum-orphan", LISTING, 1),
    ("orphan-after-comment", "migrations.checksum-orphan", LISTING, 2),
    ("orphan-last-row", "migrations.checksum-orphan", LISTING, 5),
    ("orphan-middle", "migrations.checksum-orphan", LISTING, 3),
    ("orphan-after-two-comments", "migrations.checksum-orphan", LISTING, 3),
    ("mismatch-second-down", "migrations.checksum-mismatch", "migrations/002_b.down.sql", 1),
    ("mismatch-first-statement", "migrations.checksum-mismatch", "migrations/001_a.up.sql", 1),
    ("unlisted-first-down", "migrations.checksum-unlisted", "migrations/001_a.down.sql", 1),
    ("unlisted-both-second", "migrations.checksum-unlisted", "migrations/002_b.up.sql", 1),
]


def checksum_repository(case):
    """Funkcja buduje pliki repozytorium dla przypadku wykazu sum: dwie migracje i wykaz zmodyfikowany zgodnie z przypadkiem."""
    files = merge(BASE, pair(2, "b", "ALTER TABLE a ADD COLUMN c integer;", "ALTER TABLE a DROP COLUMN c;"))
    listing = sums(files)
    if case == "mismatch-up":
        files["migrations/001_a.up.sql"] += "\n-- zmiana po zastosowaniu"
    elif case == "mismatch-down":
        files["migrations/001_a.down.sql"] += "\n-- zmiana po zastosowaniu"
    elif case == "mismatch-second":
        files["migrations/002_b.up.sql"] = files["migrations/002_b.up.sql"].replace("integer", "bigint")
    elif case == "unlisted-up":
        listing = sums(files, skip=("migrations/002_b.up.sql",))
    elif case == "unlisted-down":
        listing = sums(files, skip=("migrations/002_b.down.sql",))
    elif case == "unlisted-first":
        listing = sums(files, skip=("migrations/001_a.up.sql",))
    elif case == "orphan-first-row":
        listing = f"{'0' * 64}\tmigrations/000_gone.up.sql\n" + listing
    elif case == "orphan-after-comment":
        listing = "# wykaz sum\n" + f"{'0' * 64}\tmigrations/000_gone.up.sql\n" + listing
    elif case == "orphan-middle":
        rows = listing.splitlines(keepends=True)
        listing = "".join(rows[:2]) + f"{'0' * 64}\tmigrations/005_gone.up.sql\n" + "".join(rows[2:])
    elif case == "orphan-after-two-comments":
        listing = "# wykaz\n# sum\n" + f"{'0' * 64}\tmigrations/000_gone.up.sql\n" + listing
    elif case == "mismatch-second-down":
        files["migrations/002_b.down.sql"] += "\n-- zmiana po zastosowaniu"
    elif case == "mismatch-first-statement":
        files["migrations/001_a.up.sql"] = files["migrations/001_a.up.sql"].replace("CREATE TABLE", "CREATE  TABLE")
    elif case == "unlisted-first-down":
        listing = sums(files, skip=("migrations/001_a.down.sql",))
    elif case == "unlisted-both-second":
        listing = sums(files, skip=("migrations/002_b.up.sql", "migrations/002_b.down.sql"))
    elif case == "orphan-last-row":
        listing = listing + f"{'0' * 64}\tmigrations/009_gone.up.sql\n"
    files[LISTING] = listing
    return files


class Repository(unittest.TestCase):
    """Klasa bazowa tworzy tymczasowe repozytorium git z plikami przypadku i uruchamia kontrolę migracji."""

    def check(self, files, config=None):
        with tempfile.TemporaryDirectory(prefix="migration-case-") as scratch:
            root = os.path.join(scratch, "repository")
            os.makedirs(root)
            subprocess.run(["git", "-C", root, "init", "-q"], check=True)
            for path, text in files.items():
                full = os.path.join(root, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as stream:
                    stream.write(text if text.endswith("\n") else text + "\n")
            work = os.path.join(scratch, "work")
            os.makedirs(work)
            names = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=True).stdout.split("\0")
            try:
                return checks.analyze(root, [name for name in names if name], config or {}, work)
            except ToolMissing as error:
                self.skipTest(f"niesprawdzone: brak programu {error.name}")

    def assert_found(self, found, rule, path, line):
        places = [(item.path, item.line) for item in found if item.rule == rule]
        self.assertIn((path, line), places, f"brak {rule} w {path}:{line}; ustalenia: {[item.render() for item in found]}")


def add_cases(target, prefix, items, build):
    """Funkcja dodaje do klasy po jednym teście na przypadek korpusu."""
    for item in items:
        setattr(target, f"test_{prefix}_{item[0].replace('-', '_')}", build(item))


class StaticRules(Repository):
    pass


class DynamicRules(Repository):
    pass


class ChecksumRules(Repository):
    def test_clean_listing_is_not_reported(self):
        found = self.check(checksum_repository("clean"), STATIC)
        self.assertEqual([item for item in found if item.rule.startswith("migrations.checksum")], [])

    def test_clean_listing_with_comments_and_blank_rows(self):
        files = checksum_repository("clean")
        files[LISTING] = "# wykaz\n\n" + files[LISTING]
        self.assertEqual([item for item in self.check(files, STATIC) if item.rule.startswith("migrations.checksum")], [])

    def test_repository_without_listing_is_not_reported(self):
        files = checksum_repository("clean")
        del files[LISTING]
        self.assertEqual([item for item in self.check(files, STATIC) if item.rule.startswith("migrations.checksum")], [])

    def test_fix_appends_missing_row_and_second_run_is_clean(self):
        files = checksum_repository("unlisted-up")
        with tempfile.TemporaryDirectory(prefix="migration-fix-") as scratch:
            root = os.path.join(scratch, "repository")
            for path, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(root, path)), exist_ok=True)
                with open(os.path.join(root, path), "w", encoding="utf-8") as stream:
                    stream.write(text if text.endswith("\n") else text + "\n")
            names = [path for path in files]
            migrations = discover.discover(root, names, {})
            first = checks.checksum_findings(root, names, migrations, {"fix": True})
            second = checks.checksum_findings(root, names, migrations, {})
            self.assertTrue(any(item.rule == "migrations.checksum-unlisted" and item.fix_applied for item in first))
            self.assertEqual(second, [])


for _name, _files, _rule, _path, _line in STATIC_BUGS:
    setattr(StaticRules, f"test_bug_{_name.replace('-', '_')}", (lambda files, rule, path, line: lambda self: self.assert_found(self.check(files, STATIC), rule, path, line))(_files, _rule, _path, _line))
for _name, _files, _rule in STATIC_OK:
    setattr(StaticRules, f"test_ok_{_name.replace('-', '_')}", (lambda files, rule: lambda self: self.assertEqual([item for item in self.check(files, STATIC) if item.rule == rule], []))(_files, _rule))
for _name, _files, _rule, _path, _line in DYNAMIC_BUGS:
    setattr(DynamicRules, f"test_bug_{_name.replace('-', '_')}", (lambda files, rule, path, line: lambda self: self.assert_found(self.check(files), rule, path, line))(_files, _rule, _path, _line))
for _name, _files in DYNAMIC_OK:
    setattr(DynamicRules, f"test_ok_{_name.replace('-', '_')}", (lambda files: lambda self: self.assertEqual([item.render() for item in self.check(files, {"checksums": "none"}) if item.rule.startswith("migrations.") and "checksum" not in item.rule], []))(_files))
for _name, _rule, _path, _line in CS_BUGS:
    setattr(ChecksumRules, f"test_bug_{_name.replace('-', '_')}", (lambda case, rule, path, line: lambda self: self.assert_found(self.check(checksum_repository(case), STATIC), rule, path, line))(_name, _rule, _path, _line))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
