# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_real_project_regressions.py
# Responsibility:   Regression tests of the defects of the program found by running it on the real projects: crashing areas, incomplete tool output, duplicated route findings and false findings on SQL scripts and built sites.
# Dependencies:     services/git-test/src/danaco_git_test/engine.py, services/git-test/src/danaco_git_test/techniques/
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji usterek programu znalezionych na prawdziwych projektach: wyjątek obszaru przerywał cały przebieg (teraz krok `fail` z ustaleniem `engine.area-crashed`), oxlint
bez pola `code` i ruff z poprawką bez komunikatu rzucały wyjątek, trasa nieopisana w kontrakcie była zgłaszana raz na każdy kontrakt repozytorium, squawk lintował skrypty SQL spoza
migracji (polecenia psql dawały błędy składni), a odnośniki główne strony budowanej z tras były uznawane za zepsute."""
import json
import os
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401
from danaco_git_test import engine
from danaco_git_test.area import AreaContext
from danaco_git_test.techniques import detect_js, detect_sql
from danaco_git_test.techniques.contracts import checks as contracts
from danaco_git_test.techniques.headers import settings as header_settings
from danaco_git_test.techniques.web import seo_check


class Crashing:
    id, title = "crashing", "obszar próbny"

    def run(self, context):
        raise KeyError("code")


#: Wyjątki, które obszar może rzucić; każdy ma dać krok `fail` z ustaleniem `engine.area-crashed`.
CRASH_BUGS = (KeyError("code"), TypeError("unsupported operand"), ValueError("niepoprawna wartość"), IndexError("poza zakresem"), AttributeError("brak pola"))


def result_of(status):
    """Funkcja zwraca obszar próbny, którego wynik ma podany status i nie zawiera ustalenia o awarii."""
    from danaco_git_test.finding import AreaResult

    class Fine:
        id, title = "fine", "obszar poprawny"

        def run(self, context):
            return [] if status == "none" else [AreaResult("fine", "krok", status)]

    return Fine()


#: Obszary, które się nie zawieszają: pusty wynik, krok ok i krok fail z własnym ustaleniem.
CRASH_GOODS = ("none", "ok", "fail")


class EngineGuard(unittest.TestCase):
    def test_area_exception_becomes_a_failed_step_with_the_place_in_the_program(self):
        results = engine.run_area(Crashing(), mock.Mock(spec=AreaContext))
        self.assertEqual([item.status for item in results], ["fail"])
        finding = results[0].findings[0]
        self.assertEqual(finding.rule, "engine.area-crashed")
        self.assertIn("KeyError", finding.message)
        self.assertIn("test_real_project_regressions.py", finding.message)

    def test_every_exception_type_gives_the_crash_finding(self):
        for error in CRASH_BUGS:
            class Raising:
                id, title = "raising", "obszar zawodny"

                def run(self, context, error=error):
                    raise error

            results = engine.run_area(Raising(), mock.Mock(spec=AreaContext))
            self.assertEqual([item.rule for item in results[0].findings], ["engine.area-crashed"], repr(error))
            self.assertIn(type(error).__name__, results[0].findings[0].message)

    def test_working_areas_give_no_crash_finding(self):
        for status in CRASH_GOODS:
            results = engine.run_area(result_of(status), mock.Mock(spec=AreaContext))
            self.assertEqual([item for result in results for item in result.findings if item.rule == "engine.area-crashed"], [], status)

    def test_program_missing_is_not_swallowed(self):
        from danaco_git_test.providers import ProgramMissing

        class Missing:
            id, title = "missing", "brak"

            def run(self, context):
                raise ProgramMissing("oxlint", ["PATH"])

        with self.assertRaises(ProgramMissing):
            engine.run_area(Missing(), mock.Mock(spec=AreaContext))


class OxlintOutput(unittest.TestCase):
    def test_diagnostic_without_code_or_message_is_reported(self):
        output = json.dumps({"diagnostics": [{"filename": "src/a.ts", "labels": [{"span": {"line": 3, "column": 5}}]}]})
        with mock.patch.object(detect_js, "need", return_value="oxlint"), mock.patch.object(detect_js, "run_tool", return_value=(1, output, "")):
            found = detect_js._oxlint("/repo", ["src"])
        self.assertEqual([(item.rule, item.line) for item in found], [("oxlint:diagnostic", 3)])


class Documents(unittest.TestCase):
    def spec(self, path):
        return json.dumps({"openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "paths": {path: {"get": {"responses": {"200": {"description": "ok"}}}}}}, indent=2) + "\n"

    def files(self, first, second):
        return {"a/openapi.json": self.spec(first), "b/openapi.json": self.spec(second), "app.py": '@app.get("/metrics")\ndef metrics():\n    return 1\n'}

    def test_route_documented_in_any_contract_is_not_reported(self):
        found = contracts.analyze_files(self.files("/metrics", "/users"), {})
        self.assertEqual([item for item in found if item.rule == "contracts.route-undocumented"], [])

    def test_route_missing_from_every_contract_is_reported_once(self):
        found = [item for item in contracts.analyze_files(self.files("/users", "/orders"), {}) if item.rule == "contracts.route-undocumented"]
        self.assertEqual([(item.path, item.line) for item in found], [("app.py", 1)])
        self.assertIn("a/openapi.json", found[0].message)
        self.assertIn("b/openapi.json", found[0].message)


class SqlScripts(unittest.TestCase):
    def test_squawk_gets_only_migrations_and_sqlfluff_gets_every_script(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("deploy/roles.sql", "db/migrations/001_a.sql", "other/drizzle/0001_b.sql"):
                os.makedirs(os.path.join(root, os.path.dirname(name)), exist_ok=True)
                with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                    stream.write("SELECT 1;\n")
            with mock.patch.object(detect_sql, "sql_files", return_value=["deploy/roles.sql", "db/migrations/001_a.sql", "other/drizzle/0001_b.sql"]), \
                    mock.patch.object(detect_sql, "_squawk", return_value=[]) as squawk, mock.patch.object(detect_sql, "_sqlfluff", return_value=[]) as sqlfluff:
                detect_sql.static_deep(root, None, {}, root)
        self.assertEqual(squawk.call_args[0][1], ["db/migrations/001_a.sql", "other/drizzle/0001_b.sql"])
        self.assertEqual(len(sqlfluff.call_args[0][1]), 3)

    def test_squawk_is_not_started_without_migrations(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "roles.sql"), "w", encoding="utf-8") as stream:
                stream.write("SELECT 1;\n")
            with mock.patch.object(detect_sql, "sql_files", return_value=["roles.sql"]), mock.patch.object(detect_sql, "_squawk") as squawk, mock.patch.object(detect_sql, "_sqlfluff", return_value=[]):
                detect_sql.static_deep(root, None, {}, root)
        squawk.assert_not_called()


class BuiltSites(unittest.TestCase):
    def test_root_relative_links_are_not_checked_when_the_directory_has_no_home_page(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "public", "download"))
            self.assertTrue(seo_check.resolves(root, "public", "public/download/index.html", "/pobierz/"))

    def test_root_relative_links_are_checked_when_the_site_has_a_home_page(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "site"))
            with open(os.path.join(root, "site", "index.html"), "w", encoding="utf-8") as stream:
                stream.write("<html></html>\n")
            self.assertTrue(seo_check.resolves(root, "site", "site/index.html", "/"))
            self.assertFalse(seo_check.resolves(root, "site", "site/index.html", "/missing.html"))


class HeaderDates(unittest.TestCase):
    def test_the_date_in_the_version_field_is_allowed_by_default_as_the_project_standard_writes_it(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_GIT_TEST_HEADERS_ALLOW_DATE", None)
            self.assertTrue(header_settings.allow_date({}))
            self.assertFalse(header_settings.allow_date({"allow_date": False}))

    def test_the_variable_turns_the_rule_on(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_HEADERS_ALLOW_DATE": "0"}):
            self.assertFalse(header_settings.allow_date({}))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
