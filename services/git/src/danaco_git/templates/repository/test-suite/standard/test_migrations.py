# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/standard/test_migrations.py
# Responsibility:   Tests of the migrations.applied-changed rule and of the default exemption of migrations, fixtures and data files from headers.
# Dependencies:     tools/standard/check-project-standard.py, tools/standard/add-headers.py, git
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy reguły `migrations.applied-changed` (zmiana treści migracji istniejącej w tagu wydania albo w origin/main) i domyślnego wyłączenia migracji, fixtures i plików danych z nagłówków."""
import contextlib
import io
import os
import subprocess
import sys
import unittest

from test_check_project_standard import BASE_FILES, CheckerCase, checker
from test_headers import STANDARD_TOOLS, documents

MIGRATION = "databases/migrations/001_initial.sql"
ORIGINAL = "CREATE TABLE users (\n    id integer PRIMARY KEY,\n    name text\n);\n"
GIT = ["git", "-c", "user.email=a@b.c", "-c", "user.name=T", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]


class MigrationRuleTests(CheckerCase):
    def committed(self, files, tag=None, remote=False):
        repository = self.repository(files=files, header_exempt=("**",))
        subprocess.run([*GIT, "commit", "-q", "-m", "x", "--no-verify"], cwd=repository.root, check=True)
        if tag:
            subprocess.run([*GIT, "tag", tag], cwd=repository.root, check=True)
        if remote:
            subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=repository.root, check=True)
        return repository

    def findings(self, repository, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            checker.main(["--root", repository.root, "--format", "tsv", *(arguments or ("--full",))])
        return [line.split("\t") for line in output.getvalue().splitlines() if line.startswith("migrations.applied-changed")]

    def test_changed_applied_migration_is_reported_at_the_first_changed_line_with_the_fix(self):
        repository = self.committed({MIGRATION: ORIGINAL}, tag="v1.0.0")
        repository.write(MIGRATION, ORIGINAL.replace("name text", "name varchar(40)"))
        repository.add()
        found = self.findings(repository)
        self.assertEqual(len(found), 1)
        self.assertIn(MIGRATION, found[0])
        self.assertIn("3", found[0])
        self.assertIn("git checkout v1.0.0 -- " + MIGRATION, "\t".join(found[0]))

    def test_added_header_is_a_change_of_an_applied_migration(self):
        repository = self.committed({MIGRATION: ORIGINAL}, remote=True)
        repository.write(MIGRATION, "-- Copyright (c) 2026 Danaco Official\n" + ORIGINAL)
        repository.add()
        found = self.findings(repository)
        self.assertEqual(len(found), 1)
        self.assertIn("origin/main", "\t".join(found[0]))

    def test_unchanged_new_and_documentation_files_are_not_reported(self):
        repository = self.committed({MIGRATION: ORIGINAL, "databases/migrations/README.md": "# Migracje\n"}, tag="v1.0.0")
        repository.write("databases/migrations/002_next.sql", "ALTER TABLE users ADD COLUMN age integer;\n")
        repository.write("databases/migrations/README.md", "# Migracje zmienione\n")
        repository.add()
        self.assertEqual(self.findings(repository), [])

    def test_moved_applied_migration_is_not_reported_as_deleted(self):
        repository = self.committed({MIGRATION: ORIGINAL}, tag="v1.0.0")
        target = os.path.join(repository.root, "databases", "moved", "001_initial.sql")
        os.makedirs(os.path.dirname(target))
        os.replace(os.path.join(repository.root, MIGRATION), target)
        repository.add()
        self.assertEqual(self.findings(repository), [])

    def test_deleted_applied_migration_is_reported(self):
        repository = self.committed({MIGRATION: ORIGINAL}, tag="v1.0.0")
        os.remove(os.path.join(repository.root, MIGRATION))
        repository.add()
        found = self.findings(repository)
        self.assertEqual(len(found), 1)
        self.assertIn(MIGRATION, found[0])

    def test_other_migration_tools_are_covered(self):
        files = {"drizzle/0001_init.sql": ORIGINAL, "alembic/versions/001_init.py": "revision = '001'\n", "db/migrate/20260101_init.rb": "class Init; end\n"}
        repository = self.committed(files, tag="v1.0.0")
        for path in files:
            repository.write(path, files[path] + "-- changed\n")
        repository.add()
        self.assertEqual(sorted(item[1] for item in self.findings(repository)), sorted(files))

    def test_without_tag_and_remote_there_is_nothing_to_compare(self):
        repository = self.committed({MIGRATION: ORIGINAL})
        repository.write(MIGRATION, ORIGINAL + "-- changed\n")
        repository.add()
        self.assertEqual(self.findings(repository), [])

    def test_staged_mode_checks_only_staged_migrations(self):
        repository = self.committed({MIGRATION: ORIGINAL}, tag="v1.0.0")
        repository.write(MIGRATION, ORIGINAL + "-- changed\n")
        self.assertEqual(self.findings(repository, "--staged"), [])
        repository.add()
        self.assertEqual(len(self.findings(repository, "--staged")), 1)


class HeaderExemptionTests(CheckerCase):
    def tool(self, repository, *arguments):
        target = os.path.join(repository.root, "tools", "standard")
        os.makedirs(target, exist_ok=True)
        for name in ("check-project-standard.py", "polish-members.txt", "add-headers.py"):
            with open(os.path.join(STANDARD_TOOLS, name), encoding="utf-8") as source, open(os.path.join(target, name), "w", encoding="utf-8") as stream:
                stream.write(source.read())
        repository.add()
        return subprocess.run([sys.executable, "-I", os.path.join(target, "add-headers.py"), "--root", repository.root, *arguments], capture_output=True, text=True, check=False)

    def read(self, repository, path):
        with open(os.path.join(repository.root, path), encoding="utf-8") as stream:
            return stream.read()

    def exempt_repository(self):
        files = {"databases/migrations/001_initial.sql": ORIGINAL, "drizzle/0001.sql": ORIGINAL, "alembic/versions/001.py": "revision = '1'\n", "tests/fixtures/a.py": "x = 1\n",
                 "data/rows.csv": "a,b\n", "a.py": "print(1)\n"}
        return self.repository(header_exempt=("tools/**",), only={**BASE_FILES, **documents(), **files})

    def test_add_headers_leaves_migrations_fixtures_and_data_files_unchanged(self):
        repository = self.exempt_repository()
        names = ("databases/migrations/001_initial.sql", "drizzle/0001.sql", "alembic/versions/001.py", "tests/fixtures/a.py", "data/rows.csv")
        before = {name: self.read(repository, name) for name in names}
        done = self.tool(repository, "--write", "--year", "2026")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for name, text in before.items():
            self.assertEqual(self.read(repository, name), text, name)
        self.assertIn("Copyright (c) 2026", self.read(repository, "a.py"))

    def test_headers_rule_does_not_report_migrations_without_header(self):
        repository = self.exempt_repository()
        self.tool(repository, "--write", "--year", "2026")
        repository.add()
        self.assertNotIn("headers.required", repository.run("--full")[1])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
